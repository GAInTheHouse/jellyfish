"""Search and return to a useful zone with one byte of per-jellyfish memory.

Values 1–31 count down a surface sweep. Values 32–47 hold its compass sector
while probing deeper currents. Values 73–127 count down a sideways leg.
Values 64–71 store the active zone and the depth that got us in. Values 48–55
store the zone and a confirmed current to alternate with Deep. Bit 7 marks
recovery, with the zone in bit 6, exit bearing in bits 3–5, and elapsed days in
bits 0–2.
"""

from math import radians, sin
from random import Random

from core.action import Action
from core.depth import Depth
from core.snapshot import JellyfishSnapshot

_ACTIONS = tuple(Action(depth) for depth in Depth)
_PROBE = 32
_BALANCE = 48
_HOLD = 64
_SIDEWAYS = 72
_RECOVER = 128
_BALANCE_PERIOD = tuple(
    1 + round(0.8 * depth.speed / Depth.DEEP.speed) for depth in Depth
)


def _angle_from_exit(heading: float, state: int) -> float:
    exit_heading = ((state >> 3) & 7) * 45
    return abs((heading - exit_heading + 180) % 360 - 180)


def low_memory_action(
    snapshot: JellyfishSnapshot, breeding: bool, inside: bool, rng: Random
) -> Action:
    memory = snapshot.memory
    state = memory[0]
    if snapshot.in_predator_zone:
        memory[0] = 0
        return _ACTIONS[Depth.SURFACE]

    target = int(breeding)
    if _BALANCE <= state < _BALANCE + 8 and ((state >> 2) & 1) == target:
        entry = state & 3
        if inside:
            # A brief ride back offsets several days of Deep drift.
            return _ACTIONS[
                entry if snapshot.age_days % _BALANCE_PERIOD[entry] == 0 else Depth.DEEP
            ]
        state = _HOLD | (state & 7) if snapshot.depth == Depth.DEEP else 0
        memory[0] = state

    holding = _HOLD <= state < _HOLD + 8 and ((state >> 2) & 1) == target
    recovering = state >= _RECOVER and ((state >> 6) & 1) == target
    if inside:
        entry = int(snapshot.depth)
        if (
            recovering
            and entry != Depth.DEEP
            and _angle_from_exit(snapshot.heading, state) >= 128
        ):
            # Continue one day into the zone, then reuse the current to hold it.
            memory[0] = _BALANCE | (target << 2) | entry
            return _ACTIONS[entry]
        if entry == Depth.DEEP and holding:
            entry = state & 3
        memory[0] = _HOLD | (target << 2) | entry
        return _ACTIONS[Depth.DEEP]

    if holding:
        # A slow drift just took us out. Probe for a current pointing back.
        sector = round(snapshot.heading / 45) % 8
        entry = state & 3
        memory[0] = _RECOVER | (target << 6) | (sector << 3) | 1
        return _ACTIONS[Depth.MEDIUM if entry == Depth.DEEP else entry]

    if recovering:
        elapsed = state & 7
        if elapsed < 7 and _angle_from_exit(snapshot.heading, state) >= 100:
            memory[0] += 1
            return _ACTIONS[snapshot.depth]
        if elapsed < 3:
            memory[0] += 1
            return _ACTIONS[(snapshot.depth + 2) % 3]

    return _search(snapshot, rng)


def _search(snapshot: JellyfishSnapshot, rng: Random) -> Action:
    memory = snapshot.memory
    state = memory[0]
    if 1 < state < _PROBE:
        memory[0] -= 1
        return _ACTIONS[Depth.SURFACE]
    if state == 1 or (
        state == 0 and snapshot.depth == Depth.SURFACE and rng.random() < 0.5
    ):
        memory[0] = _PROBE + round(snapshot.heading / 22.5) % 16
        return _ACTIONS[Depth.SHALLOW]
    if _PROBE <= state < _PROBE + 16:
        surface_heading = (state - _PROBE) * 22.5
        angle = abs((snapshot.heading - surface_heading + 90) % 180 - 90)
        if angle >= 28 or (snapshot.depth == Depth.DEEP and angle >= 9):
            lateral_speed = snapshot.speed * sin(radians(angle))
            # Aim to cross about one zone radius before the next surface sweep.
            days = round(rng.uniform(0.75, 1.25) * 210 / lateral_speed)
            memory[0] = _SIDEWAYS + min(55, days - 1)
            return _ACTIONS[snapshot.depth]
        if snapshot.depth < Depth.DEEP:
            return _ACTIONS[snapshot.depth + 1]
    if _SIDEWAYS < state < _RECOVER:
        memory[0] -= 1
        return _ACTIONS[snapshot.depth]

    memory[0] = rng.randrange(10, 31) if state == 0 else rng.randrange(21, 30)
    return _ACTIONS[Depth.SURFACE]
