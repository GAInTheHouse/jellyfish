"""Compact strategy for Player 6: a full zone map and route planner in 8 bytes.

Memory layout (10 bytes when a predator map fits, otherwise 8):

    bytes 0-2   heading of each depth's current, 6 bits each (0 = not seen yet)
    bytes 3-4   vector from this jellyfish to the feeding-zone centre (x, y)
    bytes 5-6   vector from this jellyfish to the breeding-zone centre (x, y)
    byte  7     bits 0-1  leftover quarter-steps of movement in x
                bits 2-3  leftover quarter-steps of movement in y
                bit  4    feeding centre known
                bit  5    breeding centre known
                bit  6    predator centre known
    bytes 8-9   vector from this jellyfish to the predator-zone centre (x, y)

Vectors are stored in steps of 1000/256 km, so a byte wraps exactly once
around the ocean. Everything is relative to the jellyfish itself, so a
newborn's inherited copy is already correct: it is born where its parent is.

Nothing here keeps per-jellyfish state. The two caches on the brain hold
pure functions of the ocean's four current headings (decoded velocities and
travel times), which are the same for every jellyfish in a run.
"""

from __future__ import annotations

from math import cos, floor, hypot, radians, sin

from core.depth import Depth
from core.seasons import Season
from core.snapshot import JellyfishSnapshot

MIN_MEMORY = 8
PREDATOR_MEMORY = 10

_WORLD = 1000.0
_RADIUS = 200.0
_FINE_PER_KM = 1024 / _WORLD  # a "fine" unit is a quarter of a stored step
_KM_PER_FINE = _WORLD / 1024

_HEADING_CODES = 63  # codes 1..63 are real headings, 0 means unknown
_FEEDING, _BREEDING, _PREDATOR = 0, 1, 2
_VECTOR_OFFSET = (3, 5, 8)
_KNOWN_BIT = (0x10, 0x20, 0x40)

_DEPTHS = tuple(Depth)
_SPEEDS = tuple(depth.speed for depth in _DEPTHS)

_TIME_CELL_KM = 2.0  # travel times are cached on a grid this fine
_RING = tuple((cos(radians(a)), sin(radians(a))) for a in range(0, 360, 30))
_UNREACHABLE_DAYS = 10_000.0


class CompactBrain:
    """Decides a depth from the compact memory. One instance per player."""

    # Switches for ablation studies. The defaults are the full strategy.
    predator_map = True  # keep and use the predator vector when 10 bytes fit
    wrap_routes = True  # consider routes that wrap around the ocean's edge
    carry_remainder = True  # carry leftover movement instead of dropping it
    overlap_push = False  # without a predator map, shift aim out of an overlap
    refine = True  # keep correcting zone guesses after the first sighting
    ride_drift = True  # where no mix of currents holds still, time the pass
    # What the feeding and breeding vectors point at:
    #   "centre"            estimated zone centre, corrected daily
    #   "birthplace_breed"  (default) breeding: own birthplace (always inside the
    #                       breeding zone and outside the predator zone);
    #                       feeding: estimated centre as in "centre"
    #   "last_inside"       both: the last spot where it sensed it was inside
    # The predator vector always points at the estimated predator centre.
    zone_target = "birthplace_breed"
    # On first entering a zone, guess its centre one zone radius ahead along
    # the direction of travel instead of "right here" (0 turns this off).
    entry_lead_km = 0.0
    # Treat the predator zone as this much wider than it is, because its
    # centre is learned from few edge crossings and is often far off.
    predator_extra_km = 0.0

    # Day of year on which a drifting pass should cross the zone centre:
    # mid-summer for feeding, early-mid winter for breeding.
    pass_day = (135.5, 305.0)
    min_drift_km = 0.3
    ride_tolerance_km = 50.0

    predator_margin_km = 40.0
    predator_penalty_days = 8.0
    predator_penalty_km = 300.0
    explore_switch_chance = (1 / 12, 1 / 8, 1 / 4, 1 / 2)  # by depth, fast first

    def __init__(self, rng) -> None:
        self.rng = rng
        self._velocities: dict[int, tuple] = {}
        self._drifts: dict[int, tuple[float, float]] = {}
        self._near: dict[int, dict] = {}
        self._pairs: dict[tuple, list] = {}
        self._times: dict[tuple, dict] = {}

    # ------------------------------------------------------------ decision
    def choose_depth(self, s: JellyfishSnapshot) -> Depth:
        m = s.memory
        rnd = self.rng.random
        has_predator = self.predator_map and len(m) >= PREDATOR_MEMORY

        state = m[7]
        res_x, res_y = state & 3, (state >> 2) & 3

        # 1. Account for yesterday's drift. A founder has moved by its second
        #    day; a newborn has not, because it is born where its parent stood.
        age = s.age_days
        founder = s.birth_year == 1 and s.birth_day_of_year == 1
        if age >= 2 or (age == 1 and founder):
            vx, vy = s.velocity
            fx, fy = vx * _FINE_PER_KM, vy * _FINE_PER_KM
            ix, iy = floor(fx), floor(fy)
            ix += rnd() < fx - ix
            iy += rnd() < fy - iy
            if self.carry_remainder:
                ix += res_x
                iy += res_y
                shift_x, shift_y = ix >> 2, iy >> 2
                res_x, res_y = ix & 3, iy & 3
            else:
                qx, qy = ix / 4, iy / 4
                shift_x, shift_y = floor(qx), floor(qy)
                shift_x += rnd() < qx - shift_x
                shift_y += rnd() < qy - shift_y
                res_x = res_y = 0
            if shift_x or shift_y:
                for offset in _VECTOR_OFFSET[: 3 if has_predator else 2]:
                    m[offset] = (m[offset] - shift_x) & 0xFF
                    m[offset + 1] = (m[offset + 1] - shift_y) & 0xFF
            state = (state & 0xF0) | res_x | (res_y << 2)

        # 2. Remember the heading of the current at this depth.
        headings = m[0] | (m[1] << 8) | (m[2] << 16)
        bit_shift = 6 * s.depth.value
        if not (headings >> bit_shift) & 0x3F:
            code = 1 + round(s.heading / 360 * _HEADING_CODES) % _HEADING_CODES
            headings |= code << bit_shift
            m[0] = headings & 0xFF
            m[1] = (headings >> 8) & 0xFF
            m[2] = headings >> 16

        # 3. Make each zone-centre guess agree with what is sensed today
        #    (or, for remembered spots, record the spot).
        sensed = (s.in_feeding_zone, s.in_breeding_zone, s.in_predator_zone)
        vectors: list[tuple[float, float] | None] = [None, None, None]
        for zone in range(3 if has_predator else 2):
            inside = sensed[zone]
            offset = _VECTOR_OFFSET[zone]
            if not state & _KNOWN_BIT[zone]:
                if not inside:
                    continue
                state |= _KNOWN_BIT[zone]
                vector = (0.0, 0.0)
                moved = age >= 2 or (age == 1 and founder)
                if (
                    moved
                    and self.entry_lead_km
                    and self.zone_target != "last_inside"
                    and not (
                        self.zone_target == "birthplace_breed" and zone == _BREEDING
                    )
                ):
                    # yesterday's current carried it across the edge
                    vx, vy = s.velocity
                    speed = hypot(vx, vy)
                    if speed > 0:
                        lead = self.entry_lead_km / speed
                        vector = (vx * lead, vy * lead)
                self._store(m, offset, vector, res_x, res_y)
            elif zone != _PREDATOR and (
                (self.zone_target == "last_inside" and inside)
                or (
                    self.zone_target == "birthplace_breed"
                    and zone == _BREEDING
                    and age == 1
                    and not founder
                )
            ):
                # remember this spot: "I am inside the zone right here"
                vector = (0.0, 0.0)
                self._store(m, offset, vector, res_x, res_y)
            elif zone != _PREDATOR and (
                self.zone_target == "last_inside"
                or (self.zone_target == "birthplace_breed" and zone == _BREEDING)
            ):
                vector = self._load(m, offset, res_x, res_y)  # a fixed spot
            else:
                vector = self._load(m, offset, res_x, res_y)
                distance = hypot(*vector)
                if self.refine and inside != (distance <= _RADIUS):
                    if distance < 1e-6:
                        vector = (_RADIUS, 0.0)
                    else:
                        scale = _RADIUS / distance
                        vector = (vector[0] * scale, vector[1] * scale)
                    self._store(m, offset, vector, res_x, res_y)
            vectors[zone] = vector

        target_zone = (
            _FEEDING if s.season in (Season.SPRING, Season.SUMMER) else _BREEDING
        )
        in_target = sensed[target_zone]
        target = vectors[target_zone]

        if (
            self.overlap_push
            and target is not None
            and not has_predator
            and in_target
            and s.in_predator_zone
        ):
            target = self._push_away(target, 120.0)
            self._store(m, _VECTOR_OFFSET[target_zone], target, res_x, res_y)

        m[7] = state

        # 4. Decide where to drift today.
        velocities = self._velocity_table(headings)
        for index, velocity in enumerate(velocities):
            if velocity is None:
                return _DEPTHS[index]  # sample every current once first

        if target is None:
            return self._explore(s, velocities, vectors[_PREDATOR])

        predator = vectors[_PREDATOR]
        aim = target if predator is None else self._safe_aim(target, predator)

        drift_x, drift_y = self._drift(headings) if self.ride_drift else (0.0, 0.0)
        riding = drift_x != 0.0 or drift_y != 0.0
        if riding:
            # Nothing can hold still here. Follow a point that drifts as
            # slowly as the currents allow and crosses the zone centre in
            # the middle of the season, so the pass through the zone is as
            # long as possible and happens at the right time.
            days_from_pass = s.day_of_year - self.pass_day[target_zone] + 1
            aim = (aim[0] + drift_x * days_from_pass, aim[1] + drift_y * days_from_pass)

        best_depth, best_cost = s.depth, float("inf")
        for index, (vx, vy) in enumerate(velocities):
            ax, ay = aim[0] - vx, aim[1] - vy
            if riding:
                cost = self._days_to_get_near(headings, ax, ay) + hypot(ax, ay) / 1000
                penalty_scale = self.predator_penalty_days
            elif in_target:
                cost = hypot(ax, ay)
                penalty_scale = self.predator_penalty_km
            else:
                cost = self._travel_days(headings, ax, ay, False)
                penalty_scale = self.predator_penalty_days
            if predator is not None:
                gap = hypot(predator[0] - vx, predator[1] - vy)
                danger = _RADIUS + self.predator_extra_km
                if gap < danger:
                    cost += penalty_scale * (1.0 + (danger - gap) / danger)
                elif gap < danger + 25.0:
                    cost += penalty_scale * 0.5 * (danger + 25.0 - gap) / 25.0
            if cost < best_cost:
                best_depth, best_cost = _DEPTHS[index], cost
        return best_depth

    # ------------------------------------------------------------- helpers
    @staticmethod
    def _load(m: bytearray, offset: int, res_x: int, res_y: int):
        fx = (m[offset] * 4 - res_x) & 1023
        fy = (m[offset + 1] * 4 - res_y) & 1023
        if fx >= 512:
            fx -= 1024
        if fy >= 512:
            fy -= 1024
        return fx * _KM_PER_FINE, fy * _KM_PER_FINE

    def _store(self, m: bytearray, offset: int, vector, res_x: int, res_y: int) -> None:
        rnd = self.rng.random
        sx = (vector[0] * _FINE_PER_KM + res_x) / 4
        sy = (vector[1] * _FINE_PER_KM + res_y) / 4
        ix, iy = floor(sx), floor(sy)
        ix += rnd() < sx - ix
        iy += rnd() < sy - iy
        m[offset] = ix & 0xFF
        m[offset + 1] = iy & 0xFF

    def _push_away(self, vector, minimum: float):
        distance = hypot(*vector)
        if distance >= minimum:
            return vector
        if distance < 1e-6:
            angle = self.rng.random() * 6.283185307179586
            return minimum * cos(angle), minimum * sin(angle)
        scale = minimum / distance
        return vector[0] * scale, vector[1] * scale

    def _safe_aim(self, target, predator):
        """Shift the aim point away from the predator zone when they overlap."""
        cx, cy = target[0] - predator[0], target[1] - predator[1]
        cx = (cx + 500.0) % _WORLD - 500.0
        cy = (cy + 500.0) % _WORLD - 500.0
        separation = hypot(cx, cy)
        wanted = _RADIUS + self.predator_extra_km + self.predator_margin_km
        if separation >= wanted or separation < 1e-6:
            return target
        shift = min(150.0, wanted - separation) / separation
        return target[0] + cx * shift, target[1] + cy * shift

    def _explore(self, s: JellyfishSnapshot, velocities, predator) -> Depth:
        if predator is not None:
            # never drift into the mapped predator zone while searching
            gaps = [hypot(predator[0] - vx, predator[1] - vy) for vx, vy in velocities]
            danger = _RADIUS + self.predator_extra_km + 10.0
            safe = [d for d in _DEPTHS if gaps[d.value] >= danger]
            if not safe:
                return max(_DEPTHS, key=lambda d: gaps[d.value])
            if (
                s.depth in safe
                and self.rng.random() >= self.explore_switch_chance[s.depth.value]
            ):
                return s.depth
            return self.rng.choices(safe, weights=[d.speed for d in safe])[0]
        if s.in_predator_zone:
            # no map: keep going the same way, as fast as possible, to get out
            vx, vy = s.velocity
            return max(
                _DEPTHS,
                key=lambda d: velocities[d.value][0] * vx + velocities[d.value][1] * vy,
            )
        if self.rng.random() >= self.explore_switch_chance[s.depth.value]:
            return s.depth
        return self.rng.choices(_DEPTHS, weights=_SPEEDS)[0]

    def _velocity_table(self, headings: int):
        table = self._velocities.get(headings)
        if table is None:
            entries = []
            for index in range(4):
                code = (headings >> (6 * index)) & 0x3F
                if code == 0:
                    entries.append(None)
                    continue
                angle = radians((code - 1) * 360 / _HEADING_CODES)
                speed = _SPEEDS[index]
                entries.append((speed * sin(angle), -speed * cos(angle)))
            table = self._velocities[headings] = tuple(entries)
        return table

    def _drift(self, headings: int) -> tuple[float, float]:
        """Slowest net drift any mix of the four currents can achieve.

        It is (0, 0) when the currents can cancel out, which lets a jellyfish
        hold its position. Otherwise it is the point closest to zero that a
        mix of currents can reach.
        """
        drift = self._drifts.get(headings)
        if drift is not None:
            return drift
        table = self._velocity_table(headings)
        best = min(table, key=lambda v: hypot(*v))
        for i in range(4):
            for j in range(i + 1, 4):
                (ax, ay), (bx, by) = table[i], table[j]
                dx, dy = bx - ax, by - ay
                length = dx * dx + dy * dy
                if length < 1e-9:
                    continue
                t = min(1.0, max(0.0, -(ax * dx + ay * dy) / length))
                point = (ax + t * dx, ay + t * dy)
                if hypot(*point) < hypot(*best):
                    best = point
        for i in range(4):
            for j in range(i + 1, 4):
                for k in range(j + 1, 4):
                    a, b, c = table[i], table[j], table[k]
                    d1 = a[0] * b[1] - a[1] * b[0]
                    d2 = b[0] * c[1] - b[1] * c[0]
                    d3 = c[0] * a[1] - c[1] * a[0]
                    if (d1 >= 0 and d2 >= 0 and d3 >= 0) or (
                        d1 <= 0 and d2 <= 0 and d3 <= 0
                    ):
                        best = (0.0, 0.0)
        if hypot(*best) < self.min_drift_km:
            best = (0.0, 0.0)
        self._drifts[headings] = best
        return best

    def _days_to_get_near(self, headings: int, x: float, y: float) -> float:
        """Fewest days to get within `ride_tolerance_km` of a drifting point.

        Getting exactly onto a drifting point is often impossible from one
        side of it, so being close counts as arriving.
        """
        x = (x + 500.0) % _WORLD - 500.0
        y = (y + 500.0) % _WORLD - 500.0
        key = (int(x // _TIME_CELL_KM), int(y // _TIME_CELL_KM))
        cache = self._near.get(headings)
        if cache is None:
            cache = self._near[headings] = {}
        days = cache.get(key)
        if days is None:
            reach = self.ride_tolerance_km
            days = self._travel_days(headings, x, y, True)
            if hypot(x, y) <= reach:
                days = 0.0
            else:
                for ox, oy in _RING:
                    near = self._travel_days(
                        headings, x + ox * reach, y + oy * reach, True
                    )
                    days = min(days, near)
            cache[key] = days
        return days

    def _travel_days(self, headings: int, x: float, y: float, riding: bool) -> float:
        """Fewest days of drifting needed to cover the vector (x, y).

        Any trip can be made with at most two currents, so try every pair,
        for the direct route and for routes that wrap around the ocean.
        With `riding`, the destination itself moves at the slowest drift, so
        the currents are measured relative to it.
        """
        x = (x + 500.0) % _WORLD - 500.0
        y = (y + 500.0) % _WORLD - 500.0
        key = (int(x // _TIME_CELL_KM), int(y // _TIME_CELL_KM))
        cache_key = (headings, riding)
        cache = self._times.get(cache_key)
        if cache is None:
            cache = self._times[cache_key] = {}
        days = cache.get(key)
        if days is not None:
            return days

        pairs = self._pairs.get(cache_key)
        if pairs is None:
            pairs = []
            table = self._velocity_table(headings)
            if riding:
                wx, wy = self._drift(headings)
                table = [(vx - wx, vy - wy) for vx, vy in table]
            for i in range(4):
                for j in range(i + 1, 4):
                    (ax, ay), (bx, by) = table[i], table[j]
                    det = ax * by - ay * bx
                    if abs(det) > 1e-6:
                        pairs.append((by / det, -bx / det, -ay / det, ax / det))
            self._pairs[cache_key] = pairs

        cx = (key[0] + 0.5) * _TIME_CELL_KM
        cy = (key[1] + 0.5) * _TIME_CELL_KM
        wraps = (0, -1, 1, -2, 2) if self.wrap_routes else (0,)
        best = _UNREACHABLE_DAYS + hypot(cx, cy)
        for wrap_x in wraps:
            tx = cx + wrap_x * _WORLD
            for wrap_y in wraps:
                ty = cy + wrap_y * _WORLD
                for p, q, r, t in pairs:
                    a = p * tx + q * ty
                    if a < 0:
                        continue
                    b = r * tx + t * ty
                    if b >= 0 and a + b < best:
                        best = a + b
        cache[key] = best
        return best
