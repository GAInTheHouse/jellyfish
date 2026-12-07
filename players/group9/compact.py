"""Compact policy adapted from Group 5, with its original algorithm credited here.

Spring and summer are for finding and holding food. In fall, jellyfish with
offspring capacity head for a nursery. A sighting corrects the estimated map;
if danger overlaps the destination, the jellyfish aims for the safer side.
"""

from itertools import pairwise, product
from math import ceil, cos, floor, hypot, sin, sqrt, tau

from core.action import Action
from core.constants import (
    DAYS_PER_SEASON,
    DAYS_PER_YEAR,
    EAT_DAYS_PER_OFFSPRING,
    EAT_DAYS_TO_MATURE,
    OCEAN_SIZE,
    ZONE_RADIUS,
)
from core.depth import Depth
from core.player import Player
from core.seasons import Season
from core.snapshot import JellyfishSnapshot
from players.group9.low_memory import low_memory_action

# All distances below are in map cells. One complete trip around the ocean is 256.
_CELL = OCEAN_SIZE / 256
_RADIUS = ZONE_RADIUS / _CELL
_FOOD, _NURSERY, _DANGER = 2, 4, 6
_DEPTHS = tuple(Depth)
_APPROACH_DAYS = (1, 2, 3, 5, 8, 13, 21)
_ALIGNED_APPROACH_DAYS = (*_APPROACH_DAYS, 28)
_FIRST_BIRTH_FOOD_DAYS = EAT_DAYS_TO_MATURE + EAT_DAYS_PER_OFFSPRING
_TORUS_IMAGES = tuple(product((-256, 0, 256), repeat=2))

# Two compass readings per byte. Zero means unseen; 1..15 name compass sectors.
# This lookup contains only geometry and the four speeds given by the game.
_SECTORS = 15
_DRIFT = tuple(
    ((0.0, 0.0),)
    + tuple(
        (
            depth.speed / _CELL * sin(tau * i / _SECTORS),
            -depth.speed / _CELL * cos(tau * i / _SECTORS),
        )
        for i in range(_SECTORS)
    )
    for depth in _DEPTHS
)

Point = tuple[float, float]


def _wrap(offset: float) -> float:
    """Shortest signed displacement along one axis of the ocean."""
    return (offset + 128) % 256 - 128


def _distance_sq(point: Point, x: float, y: float) -> float:
    dx = _wrap(point[0] - x)
    dy = _wrap(point[1] - y)
    return dx * dx + dy * dy


def _read_site(memory: bytearray, site: int) -> Point | None:
    x, y = memory[site], memory[site + 1]
    if x == y == 0:
        return None
    return x - 128, y - 128


def _write_site(memory: bytearray, site: int, x: float, y: float) -> None:
    x_byte = (128 + round(x)) % 256
    y_byte = (128 + round(y)) % 256
    if x_byte == y_byte == 0:
        x_byte = 1  # Keep (0, 0) available for an undiscovered site.
    memory[site], memory[site + 1] = x_byte, y_byte


def _correct_center(x: float, y: float, inside: bool) -> Point:
    """Use today's zone reading to correct the center estimated from drift."""
    distance = hypot(x, y)
    if distance == 0 or inside == (distance <= _RADIUS):
        return x, y
    # Inside puts the center within one radius; outside puts it farther away.
    correction = _RADIUS - distance
    if abs(correction) <= 6:
        edge = _RADIUS / distance
        stored_distance = hypot(round(x * edge), round(y * edge))
        if inside != (stored_distance <= _RADIUS):
            correction += -1 if inside else 1  # Cross the boundary after byte rounding.
    scale = 1 + max(-6.0, min(6.0, correction)) / distance
    return x * scale, y * scale


def _observe_currents(snapshot: JellyfishSnapshot) -> tuple[int, int, int, int]:
    sector = 1 + round(snapshot.heading * _SECTORS / 360) % _SECTORS
    slot, half = divmod(snapshot.depth, 2)
    shift = 4 * half
    snapshot.memory[slot] = (snapshot.memory[slot] & ~(15 << shift)) | (sector << shift)
    return _read_headings(snapshot.memory)


def _read_headings(memory: bytearray) -> tuple[int, int, int, int]:
    first, second = memory[0], memory[1]
    return first & 15, first >> 4, second & 15, second >> 4


def _aligned_with_surface(headings: tuple[int, int, int, int]) -> bool:
    return all(
        (heading - headings[0]) % _SECTORS in (0, 1, _SECTORS - 1)
        for heading in headings[1:]
    )


def _can_reverse(
    headings: tuple[int, int, int, int], snapshot: JellyfishSnapshot
) -> bool:
    """Check that the currents can hold position despite compass rounding."""
    sector = 360 / _SECTORS
    bearings = sorted(
        (snapshot.heading % 360, 0.0)
        if depth == snapshot.depth
        else ((headings[depth] - 1) * sector, sector / 2)
        for depth in _DEPTHS
    )
    first, error = bearings[0]
    bearings.append((first + 360, error))
    return all(
        right - left + left_error + right_error < 180
        for (left, left_error), (right, right_error) in pairwise(bearings)
    )


def _danger_cost(danger: Point | None, x: float, y: float) -> float:
    if danger is None:
        return 0.0
    # We saw part of a predator zone. Give that spot a berth smaller than its radius.
    return 3 * max(0.0, (0.9 * _RADIUS) ** 2 - _distance_sq(danger, x, y))


def _feeding_pass(center: Point, drift: Point) -> tuple[int, int] | None:
    """First and last whole days inside a conservative interior of the zone."""
    vx, vy = drift
    x, y = center
    speed_sq = vx * vx + vy * vy
    cross = vx * y - vy * x
    chord_sq = (0.85 * _RADIUS) ** 2 - cross * cross / speed_sq
    if chord_sq <= 0:
        return None
    middle = (vx * x + vy * y) / speed_sq
    half_days = sqrt(chord_sq / speed_sq)
    return ceil(middle - half_days), floor(middle + half_days)


def _overlap_days(window: tuple[int, int] | None, start: int, stop: int) -> int:
    if window is None:
        return 0
    return max(0, min(stop, window[1]) - max(start, window[0]) + 1)


def _clear_feeding_pass(danger: Point, drift: Point, days: int) -> bool:
    """Check the whole drift segment against wrapping images of the hazard."""
    vx, vy = drift
    speed_sq = vx * vx + vy * vy
    clearance_sq = (1.16 * _RADIUS) ** 2
    for wrap_x, wrap_y in _TORUS_IMAGES:
        x, y = danger[0] + wrap_x, danger[1] + wrap_y
        closest_day = min(days, max(0.0, (vx * x + vy * y) / speed_sq))
        if (x - vx * closest_day) ** 2 + (y - vy * closest_day) ** 2 < clearance_sq:
            return False
    return True


class CompactPolicy(Player):
    """Spend summer at food and spend winter capacity at a safe nursery.

    Each jellyfish keeps its compass in bytes 0..1. The remaining six bytes
    hold the relative positions of food, nursery and danger, two bytes each.
    Offspring inherit these bearings and sites from their parent.
    """

    def act(self, snapshot: JellyfishSnapshot) -> Action:
        breeding = (
            snapshot.season in (Season.FALL, Season.WINTER)
            and snapshot.reproduction_capacity > 0
        )
        inside = snapshot.in_breeding_zone if breeding else snapshot.in_feeding_zone
        if len(snapshot.memory) < 8:
            return low_memory_action(snapshot, breeding, inside, self.rng)

        action = self._navigate(snapshot, breeding, inside)
        if (
            breeding
            and not inside
            and not snapshot.in_predator_zone
            and action.depth < snapshot.depth
            and self._safer_nursery_step(snapshot, action.depth)
        ):
            return Action(snapshot.depth)
        if (
            snapshot.season == Season.SPRING
            and not inside
            and not snapshot.in_predator_zone
            and action.depth != Depth.DEEP
            and self._pace_feeding_approach(snapshot, action.depth)
        ):
            return Action(Depth.DEEP)
        return action

    def _safer_nursery_step(self, snapshot: JellyfishSnapshot, course: Depth) -> bool:
        """Apply Group 7's predator avoidance to a short step near the nursery."""
        age = snapshot.age_days
        lead = 3 * DAYS_PER_SEASON + 1 - snapshot.day_of_year
        age_at_winter = age + max(0, lead)
        age_at_next_winter = age + lead + DAYS_PER_YEAR
        if age >= DAYS_PER_YEAR:
            return False
        if not age_at_winter < self.lifetime_days <= age_at_next_winter:
            return False  # Apply this to a young jellyfish's only breeding winter.

        center = _read_site(snapshot.memory, _NURSERY)
        danger = _read_site(snapshot.memory, _DANGER)
        if center is None or danger is None:
            return False
        interior_sq = (0.75 * _RADIUS) ** 2
        if _distance_sq(center, 0, 0) > interior_sq:
            return False
        if _distance_sq(danger, 0, 0) <= _RADIUS**2:
            return False  # The estimate disagrees with today's observation.

        # Only the current layer's heading and speed are known exactly.
        vx, vy = snapshot.velocity[0] / _CELL, snapshot.velocity[1] / _CELL
        if _distance_sq(danger, vx, vy) < (_RADIUS + 4) ** 2:
            return False
        if _distance_sq(center, vx, vy) > interior_sq:
            return False

        headings = _read_headings(snapshot.memory)
        if 0 in headings:
            return False
        ax, ay = _DRIFT[course][headings[course]]
        error = 2 * course.speed / _CELL * sin(tau / (4 * _SECTORS))
        if _distance_sq(danger, ax, ay) >= (_RADIUS - error) ** 2:
            return False

        # Waiting on a safer current can cost the nursery pass in one-way flow.
        return _can_reverse(headings, snapshot)

    def _pace_feeding_approach(
        self, snapshot: JellyfishSnapshot, course: Depth
    ) -> bool:
        """Use Group 7's seasonal timing idea for a young jellyfish's only winter."""
        age = snapshot.age_days
        lead = DAYS_PER_SEASON + 1 - snapshot.day_of_year
        age_at_winter = age + lead + 2 * DAYS_PER_SEASON
        if age >= DAYS_PER_YEAR or not 7 <= lead <= 65:
            return False
        if not age_at_winter < self.lifetime_days <= age_at_winter + DAYS_PER_YEAR:
            return False

        center = _read_site(snapshot.memory, _FOOD)
        headings = _read_headings(snapshot.memory)
        if (
            center is None
            or 0 in headings
            or headings[course] != headings[Depth.DEEP]
            or _aligned_with_surface(headings)
        ):
            return False

        # A nine-sector gap implies one-way drift even with rounding error.
        ordered = sorted(headings)
        gap = max(
            ordered[0] + _SECTORS - ordered[-1],
            *(b - a for a, b in pairwise(ordered)),
        )
        if gap < 9:
            return False

        sensed = snapshot.velocity[0] / _CELL, snapshot.velocity[1] / _CELL
        drift = (
            sensed
            if snapshot.depth == Depth.DEEP
            else _DRIFT[Depth.DEEP][headings[Depth.DEEP]]
        )
        vx, vy = drift
        speed = hypot(vx, vy)
        x, y = center
        along = (vx * x + vy * y) / speed
        across = abs(vx * y - vy * x) / speed
        # Start well upstream and close to the same lane as the slow current.
        if along < 1.4 * _RADIUS or across > 0.52 * _RADIUS:
            return False

        slow = _feeding_pass(center, drift)
        if slow is None or not slow[0] <= lead <= slow[1]:
            return False
        end = min(lead + DAYS_PER_SEASON - 1, self.lifetime_days - age - 1)
        slow_days = _overlap_days(slow, lead, end)
        if slow_days < _FIRST_BIRTH_FOOD_DAYS:
            return False

        cx, cy = (
            sensed if course == snapshot.depth else _DRIFT[course][headings[course]]
        )
        faster = _feeding_pass((x - (cx - vx), y - (cy - vy)), drift)
        fast_days = _overlap_days(faster, lead, end)
        if fast_days >= _FIRST_BIRTH_FOOD_DAYS or slow_days - fast_days < 2:
            return False

        danger = _read_site(snapshot.memory, _DANGER)
        return danger is None or _clear_feeding_pass(danger, drift, min(end, slow[1]))

    def _navigate(
        self, snapshot: JellyfishSnapshot, breeding: bool, inside: bool
    ) -> Action:
        headings = _observe_currents(snapshot)
        site = _NURSERY if breeding else _FOOD
        self._update_map(snapshot, site)
        danger = _read_site(snapshot.memory, _DANGER)
        if snapshot.in_predator_zone:
            return Action(self._escape(headings, danger))

        # Sample each layer once. The currents then stay fixed for the whole run.
        if 0 in headings:
            return Action(Depth(headings.index(0)))
        if headings.count(headings[0]) == len(_DEPTHS):
            # The compass gives us a single direction, so use speed to pace a pass.
            return Action(Depth.DEEP if inside else Depth.SURFACE)
        currents = tuple(_DRIFT[d][headings[d]] for d in _DEPTHS)
        center = _read_site(snapshot.memory, site)
        if center is None:
            return Action(self._search_with_currents(snapshot.depth, currents))

        goal = self._safe_side(center, danger)
        # Currents within a sector of Surface can change speed but cannot reverse.
        aligned = _aligned_with_surface(headings)
        if inside:
            if aligned and _danger_cost(danger, *currents[Depth.DEEP]) == 0:
                return Action(Depth.DEEP)
            return Action(self._hold(goal, danger, currents))
        if _distance_sq(goal, 0, 0) <= 4:
            goal = center  # The estimated safe side was just outside the patch.
        course = self._quick_course(goal, danger, currents, aligned)
        if course is not None:
            return Action(course)
        goal = self._detour(goal, danger)
        course = self._travel(goal, danger, currents)
        if course is None:
            course = self._search_with_currents(snapshot.depth, currents)
        return Action(course)

    @staticmethod
    def _safe_side(goal: Point, danger: Point | None) -> Point:
        """If two zones overlap, aim for the half of the useful patch facing away."""
        if danger is None:
            return goal
        dx, dy = _wrap(goal[0] - danger[0]), _wrap(goal[1] - danger[1])
        separation = hypot(dx, dy)
        clearance = 1.25 * _RADIUS - separation
        if separation == 0 or clearance <= 0:
            return goal
        shift = min(clearance, 0.55 * _RADIUS) / separation
        return _wrap(goal[0] + dx * shift), _wrap(goal[1] + dy * shift)

    @staticmethod
    def _detour(goal: Point, danger: Point | None) -> Point:
        """If the direct route cuts across danger, pass on the nearer side."""
        if danger is None:
            return goal
        gx, gy = goal
        length_sq = gx * gx + gy * gy
        if length_sq == 0:
            return goal
        # Use the image of the hazard nearest the middle of this wrapped route.
        hx = gx / 2 + _wrap(danger[0] - gx / 2)
        hy = gy / 2 + _wrap(danger[1] - gy / 2)
        along = (hx * gx + hy * gy) / length_sq
        if not 0 < along < 1:
            return goal
        if hypot(hx - along * gx, hy - along * gy) >= 1.1 * _RADIUS:
            return goal

        # Two waypoints on opposite sides of the disk, perpendicular to its
        # bearing to the destination. Continue toward the nearer waypoint.
        dx, dy = _wrap(gx - hx), _wrap(gy - hy)
        length = hypot(dx, dy)
        if length == 0:
            return goal
        offset = 1.35 * _RADIUS / length
        left = (_wrap(hx - dy * offset), _wrap(hy + dx * offset))
        right = (_wrap(hx + dy * offset), _wrap(hy - dx * offset))
        return min((left, right), key=lambda p: p[0] * p[0] + p[1] * p[1])

    def _update_map(self, snapshot: JellyfishSnapshot, target: int) -> None:
        # A baby starts where its parent spawned, before the parent's drift.
        first_turn = snapshot.age_days == 0 or (
            snapshot.age_days == 1
            and (snapshot.birth_year, snapshot.birth_day_of_year) != (1, 1)
        )
        vx, vy = (0.0, 0.0) if first_turn else snapshot.velocity
        # Round stochastically so repeated fractional steps do not bias the map.
        step_x = floor(vx / _CELL + self.rng.random())
        step_y = floor(vy / _CELL + self.rng.random())

        for site, inside in (
            (_FOOD, snapshot.in_feeding_zone),
            (_NURSERY, snapshot.in_breeding_zone),
            (_DANGER, snapshot.in_predator_zone),
        ):
            old = _read_site(snapshot.memory, site)
            if old is None:
                if inside:
                    inset = (
                        (0.5 if site == _DANGER else 0.25) * _RADIUS / snapshot.speed
                    )
                    _write_site(snapshot.memory, site, vx * inset, vy * inset)
                continue
            if first_turn:
                continue  # The parent already recorded this observation at the birth site.
            x, y = _wrap(old[0] - step_x), _wrap(old[1] - step_y)
            if not inside and site in (target, _DANGER) and x * x + y * y <= 4:
                # Check arrival before correction. Keep off-season sites for later visits.
                snapshot.memory[site] = snapshot.memory[site + 1] = 0
                continue
            if (
                inside
                and site != _DANGER
                and not snapshot.in_predator_zone
                and hypot(x, y) > 0.7 * _RADIUS
            ):
                # We already found a safe patch near the rim. Anchor here instead
                # of crossing the zone again to reach an older estimate.
                inset = 0.25 * _RADIUS / snapshot.speed
                x, y = vx * inset, vy * inset
            x, y = _correct_center(x, y, inside)
            _write_site(snapshot.memory, site, x, y)

    @staticmethod
    def _escape(headings: tuple[int, ...], danger: Point | None) -> Depth:
        """Take the current that opens the most distance from the dangerous spot."""
        best_depth, best_distance = Depth.SURFACE, -1.0
        if danger is not None:
            for depth in _DEPTHS:
                if headings[depth]:
                    vx, vy = _DRIFT[depth][headings[depth]]
                    distance = _distance_sq(danger, 3 * vx, 3 * vy)
                    if distance > best_distance:
                        best_depth, best_distance = depth, distance
        return best_depth

    @staticmethod
    def _hold(goal: Point, danger: Point | None, currents: tuple[Point, ...]) -> Depth:
        """Inside a useful patch, just score tomorrow's four possible positions."""
        best_depth, best_score = Depth.DEEP, float("inf")
        for depth, (vx, vy) in zip(_DEPTHS, currents):
            score = _distance_sq(goal, vx, vy) + _danger_cost(danger, vx, vy)
            if score < best_score:
                best_depth, best_score = depth, score
        return best_depth

    @staticmethod
    def _quick_course(
        goal: Point, danger: Point | None, currents: tuple[Point, ...], aligned: bool
    ) -> Depth | None:
        """Look for an early arrival inside the target with a clear approach."""
        horizons = _ALIGNED_APPROACH_DAYS if aligned else _APPROACH_DAYS
        for days in horizons:
            best_depth, closest = None, (0.5 * _RADIUS) ** 2
            for depth, (vx, vy) in zip(_DEPTHS, currents):
                x, y = vx * days, vy * days
                distance = _distance_sq(goal, x, y)
                if distance >= closest:
                    continue
                if danger is not None and any(
                    _distance_sq(danger, x * fraction, y * fraction) < _RADIUS**2
                    for fraction in (0.25, 0.5, 0.75, 1.0)
                ):
                    continue
                best_depth, closest = depth, distance
            if best_depth is not None:
                return best_depth
        return None

    @staticmethod
    def _travel(
        goal: Point, danger: Point | None, currents: tuple[Point, ...]
    ) -> Depth | None:
        """Try a short ride, with the option to change currents once along the way."""
        distance = _distance_sq(goal, 0, 0)
        short_leg = 2 if distance < (0.5 * _RADIUS) ** 2 else 8
        for days in (short_leg, 24):
            best_depth, best_score = None, distance
            legs = tuple((vx * days, vy * days) for vx, vy in currents)
            for depth, (x, y) in zip(_DEPTHS, legs):
                # How close could we come if we switched at the end of this ride?
                first_distance = _distance_sq(goal, x, y)
                closest = first_distance
                for vx, vy in legs:
                    end_x, end_y = x + vx, y + vy
                    cost = _distance_sq(goal, end_x, end_y) + _danger_cost(
                        danger, end_x, end_y
                    )
                    closest = min(closest, cost)
                # Prefer a safe first leg; break ties in favor of progress today.
                risk = max(
                    _danger_cost(danger, x / 2, y / 2), _danger_cost(danger, x, y)
                )
                score = 0.9 * closest + 0.1 * first_distance + risk
                if score < best_score:
                    best_depth, best_score = depth, score
            if best_depth is not None:
                return best_depth
        return None

    def _search_with_currents(
        self, current_depth: Depth, currents: tuple[Point, ...]
    ) -> Depth:
        """Alternate surface passes with the layer that moves farthest sideways."""
        sx, sy = currents[Depth.SURFACE]
        scale = _CELL / hypot(sx, sy)
        sideways = tuple(abs(sx * y - sy * x) * scale for x, y in currents)
        lateral = max(_DEPTHS[1:], key=sideways.__getitem__)
        speed = sideways[lateral]
        if speed < 0.1:
            return Depth.SURFACE
        if current_depth == Depth.SURFACE:
            return lateral if self.rng.randrange(18) == 0 else Depth.SURFACE
        # Randomized leg lengths spread founders across lanes without another byte.
        shift_days = min(75, ceil(225 / speed))
        if current_depth == lateral and self.rng.randrange(shift_days):
            return lateral
        return Depth.SURFACE
