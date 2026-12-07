"""Strategy for 3-5 bytes: remember the way back to the feeding zone.

Memory holds our rough offset from the estimated feeding centre and the heading
of each current. That is enough to stay in the zone and to return to it.

| Bytes | Offset (bits per axis) | Heading (each) | Breeding route | Lost counter |
| :---- | ---------------------: | -------------: | -------------: | -----------: |
| 3     |                      5 |              3 |              0 |            0 |
| 4     |                      6 |              3 |              4 |            2 |
| 5     |                      7 |              4 |              4 |            4 |

Two more bits record whether the feeding zone is known and whether we were in
it yesterday. The breeding zone is not mapped: its route is inherited and
mutates (4-5 bytes), or is mostly wandering (3 bytes).
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from math import cos, radians, sin

from core.action import Action
from core.depth import Depth
from core.geometry import wrap
from core.seasons import Season
from core.snapshot import JellyfishSnapshot
from players.group8 import zones
from players.group8.memory import _Bits, _decode_coordinate, _encode_coordinate
from players.group8.navigation import Velocities, delta, dwell, greedy, plan


@dataclass(frozen=True)
class Layout:
    pos: int  # bits per offset coordinate
    head: int  # bits per current heading
    route: int  # bits of inherited breeding route
    lost: int  # bits of lost-day counter

    @property
    def bits(self) -> int:
        return 2 * self.pos + 4 * self.head + 2 + self.route + self.lost


LAYOUTS = {
    3: Layout(pos=5, head=3, route=0, lost=0),
    4: Layout(pos=6, head=3, route=4, lost=2),
    5: Layout(pos=7, head=4, route=4, lost=4),
}
MIN_BYTES = min(LAYOUTS)
MUTATION_CHANCE = 0.05
PATIENCE_DAYS = 90  # days lost, on average, before forgetting the feeding zone
WANDER_DAYS = 30  # how long to keep one depth while exploring
ZONE = (0.0, 0.0)  # the feeding centre is the origin


def act(s: JellyfishSnapshot, rng: random.Random, newborn: bool, founder: bool):
    layout = LAYOUTS[len(s.memory)]
    bits = _Bits(int.from_bytes(s.memory, "little"))
    pos = tuple(_decode_coordinate(bits.read(layout.pos), layout.pos) for _ in "xy")
    levels = (1 << layout.head) - 1
    headings = [bits.read(layout.head) for _ in Depth]  # 0 means "not seen yet"
    known, was_inside = bits.read(1), bits.read(1)
    route = bits.read(layout.route)
    count = bits.read(layout.lost)

    first = founder or newborn
    if founder:
        route = rng.getrandbits(layout.route) if layout.route else 0
    elif newborn:
        for start in range(0, layout.route, 2):
            if rng.random() < MUTATION_CHANCE:
                route ^= rng.randrange(1, 4) << start
    if first:
        count = 0
    else:
        pos = wrap(pos[0] + s.velocity[0]), wrap(pos[1] + s.velocity[1])
    headings[s.depth] = 1 + round(s.heading / 360 * levels) % levels

    velocity = (0.0, 0.0) if first else s.velocity
    inside = s.in_feeding_zone
    if known:
        was = inside if first else bool(was_inside)
        moved = zones.refine(ZONE, pos, velocity, inside, was)
        shift = delta(ZONE, moved)
        pos = wrap(pos[0] - shift[0]), wrap(pos[1] - shift[1])
    elif inside:
        center = zones.first_estimate(ZONE, velocity, not first and not was_inside)
        pos = wrap(-center[0]), wrap(-center[1])
        known = 1

    to_breed = s.season in (Season.FALL, Season.WINTER) and s.reproduction_capacity > 0
    if layout.lost:
        # away for too long: the estimate is probably wrong, so search afresh
        steps = (1 << layout.lost) - 1
        if inside or to_breed:
            count = 0
        elif known and rng.random() < steps / PATIENCE_DAYS:
            count += 1
        if count >= steps:
            count, known = 0, 0

    velocities: Velocities = {}
    for depth, raw in zip(Depth, headings):
        if raw:
            angle = radians((raw - 1) * 360 / levels)
            velocities[int(depth)] = depth.speed * sin(angle), -depth.speed * cos(angle)
    velocities[int(s.depth)] = s.velocity

    unseen = [int(d) for d, raw in zip(Depth, headings) if not raw]
    wander = (s.day_of_year // WANDER_DAYS + s.birth_day_of_year) % len(Depth)
    if s.in_predator_zone:
        depth = int(Depth.SURFACE)
    elif unseen:
        depth = unseen[0]
    elif to_breed:
        if s.in_breeding_zone:
            depth = dwell(ZONE, ZONE, velocities)
        elif layout.route:
            depth = route & 3 if rng.random() < 0.5 else route >> 2
        else:
            depth = rng.randrange(4) if rng.random() < 0.5 else wander
    elif inside:
        depth = dwell(pos, ZONE, velocities)
    elif known:
        depth = (plan(pos, [ZONE], velocities) or greedy(pos, ZONE, velocities)).depth
    else:
        depth = wander

    out = _Bits()
    for value in pos:
        out.write(layout.pos, _encode_coordinate(value, layout.pos, rng))
    for raw in headings:
        out.write(layout.head, raw)
    out.write(1, known)
    out.write(1, inside)
    out.write(layout.route, route)
    out.write(layout.lost, count)
    s.memory[:] = out.value.to_bytes(len(s.memory), "little")
    return Action(Depth(depth))
