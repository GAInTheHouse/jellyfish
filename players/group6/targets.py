"""Small-memory strategy for Player 6 (3-7 bytes): store only the two targets.

Tracking needs no stored currents: each day the jellyfish senses the exact
velocity of the current it just rode, which is all it takes to keep the zone
vectors up to date. Without the other currents' headings it cannot plan a
route, so it chooses depths by "keep it if it helps, otherwise try another":
stay on a current while it carries the jellyfish towards its target, and
switch to the next depth when it does not.

Memory is one little-endian bit field, sized to the memory available:

    bits 0 .. r-1         leftover movement in x, in fine units (r bits)
    bits r .. 2r-1        leftover movement in y
    bit  2r               feeding centre found
    then 4 fields of v bits: feeding vector x, y; breeding vector x, y

A vector field holds a whole number of steps of 1000 / 2^v km, so a field
wraps exactly once around the ocean. The shared leftover makes every vector
r bits finer than it is stored. The breeding vector points at the
jellyfish's own birthplace, which is always inside the breeding zone and
outside the predator zone, so it needs no "found" flag: zeroed memory
already means "here", which is right for a founder on its first day.
"""

from __future__ import annotations

from math import floor, hypot

from core.depth import Depth
from core.seasons import Season
from core.snapshot import JellyfishSnapshot

MIN_MEMORY = 3  # at 2 bytes the map is too coarse; the random walk does better

_WORLD = 1000.0
_RADIUS = 200.0
_DEPTHS = tuple(Depth)
_SPEEDS = tuple(depth.speed for depth in _DEPTHS)

# (vector bits per axis, leftover bits per axis) by memory size in bytes.
# Each fits in 8 x bytes: 4 v + 2 r + 1 bits.
_LAYOUTS = {
    3: (5, 1),  # 31 km steps, tracked to 16 km
    4: (7, 1),  # 7.8 km steps, tracked to 3.9 km
    5: (8, 3),  # 3.9 km steps, tracked to 0.5 km
}
_DEFAULT_LAYOUT = (8, 4)  # 6 and 7 bytes: 3.9 km steps, tracked to 0.24 km


def layout(memory_size: int) -> tuple[int, int]:
    return _LAYOUTS.get(memory_size, _DEFAULT_LAYOUT)


class TargetsBrain:
    """Decides a depth from two stored target vectors. One per player."""

    hold_radius_km = 60.0  # inside the target: switch if drifting further
    min_progress = 0.3  # stay on a current only if this share of it helps
    explore_switch_chance = (1 / 12, 1 / 8, 1 / 4, 1 / 2)  # by depth, fast first

    def __init__(self, rng) -> None:
        self.rng = rng

    def choose_depth(self, s: JellyfishSnapshot) -> Depth:
        m = s.memory
        size = len(m)
        v_bits, r_bits = layout(size)
        fine_bits = v_bits + r_bits
        fine_per_km = (1 << fine_bits) / _WORLD
        v_mask, r_mask = (1 << v_bits) - 1, (1 << r_bits) - 1
        rnd = self.rng.random

        bits = int.from_bytes(m, "little")
        res_x = bits & r_mask
        res_y = (bits >> r_bits) & r_mask
        feed_found = (bits >> (2 * r_bits)) & 1
        base = 2 * r_bits + 1
        fields = [(bits >> (base + i * v_bits)) & v_mask for i in range(4)]

        # 1. Account for yesterday's drift (a newborn has not moved yet).
        age = s.age_days
        founder = s.birth_year == 1 and s.birth_day_of_year == 1
        if age >= 2 or (age == 1 and founder):
            vx, vy = s.velocity
            fx, fy = vx * fine_per_km, vy * fine_per_km
            ix, iy = floor(fx), floor(fy)
            ix += (rnd() < fx - ix) + res_x
            iy += (rnd() < fy - iy) + res_y
            shift_x, shift_y = ix >> r_bits, iy >> r_bits
            res_x, res_y = ix & r_mask, iy & r_mask
            for i in (0, 2):
                fields[i] = (fields[i] - shift_x) & v_mask
                fields[i + 1] = (fields[i + 1] - shift_y) & v_mask

        def load(i: int) -> tuple[float, float]:
            out = []
            for value, res in ((fields[i], res_x), (fields[i + 1], res_y)):
                fine = ((value << r_bits) - res) & ((1 << fine_bits) - 1)
                if fine >= 1 << (fine_bits - 1):
                    fine -= 1 << fine_bits
                out.append(fine / fine_per_km)
            return out[0], out[1]

        def store(i: int, vector: tuple[float, float]) -> None:
            for k, (km, res) in enumerate(((vector[0], res_x), (vector[1], res_y))):
                steps = (km * fine_per_km + res) / (1 << r_bits)
                whole = floor(steps)
                whole += rnd() < steps - whole
                fields[i + k] = whole & v_mask

        # 2. Breeding: a newborn's birthplace is its breeding target.
        if age == 1 and not founder:
            store(2, (0.0, 0.0))

        # 3. Feeding: first sighting sets the guess, then keep it consistent.
        if not feed_found:
            if s.in_feeding_zone:
                feed_found = 1
                store(0, (0.0, 0.0))
        else:
            vector = load(0)
            distance = hypot(*vector)
            if s.in_feeding_zone != (distance <= _RADIUS):
                if distance < 1e-6:
                    vector = (_RADIUS, 0.0)
                else:
                    scale = _RADIUS / distance
                    vector = (vector[0] * scale, vector[1] * scale)
                store(0, vector)

        bits = res_x | (res_y << r_bits) | (feed_found << (2 * r_bits))
        for i, value in enumerate(fields):
            bits |= value << (base + i * v_bits)
        m[:] = bits.to_bytes(size, "little")

        # 4. Decide where to drift today.
        feeding_season = s.season in (Season.SPRING, Season.SUMMER)
        if feeding_season and not feed_found:
            return self._explore(s)
        target = load(0) if feeding_season else load(2)
        in_target = s.in_feeding_zone if feeding_season else s.in_breeding_zone

        vx, vy = s.velocity
        speed = hypot(vx, vy)
        ahead = hypot(target[0] - vx, target[1] - vy)
        if in_target:
            # stay close: keep a current only while it heads back towards the
            # target, or keeps the jellyfish within the hold radius of it
            keep = ahead <= self.hold_radius_km or ahead < hypot(*target)
        else:
            keep = speed > 0 and hypot(*target) - ahead >= self.min_progress * speed
        if keep:
            return s.depth
        return _DEPTHS[(s.depth.value + 1) % 4]

    def _explore(self, s: JellyfishSnapshot) -> Depth:
        if s.in_predator_zone:
            return s.depth  # keep going straight to get out
        if self.rng.random() >= self.explore_switch_chance[s.depth.value]:
            return s.depth
        return self.rng.choices(_DEPTHS, weights=_SPEEDS)[0]
