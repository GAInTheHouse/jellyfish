"""Group 5 uses a compass, three remembered places, and mixed rides on currents.

Spring and summer are for finding and holding food. In fall, jellyfish with
offspring capacity head for a nursery. Every zone boundary crossing pins that
zone's center one radius from the crossing point, and with enough memory the
last few crossings are kept so the center can be worked out from them.
Switching currents day by day gives any average velocity that a mix of the four
currents allows, so a jellyfish can steer along headings no single current
offers. When the currents cannot cancel out, a jellyfish times its arrival and
rides the slowest mix through the zone instead of holding still. If danger
overlaps the destination, the jellyfish aims for the safer side.

What is remembered, and how finely, depends on the memory size (see _SMALL_LAYOUTS).
Below 4 bytes there is no room for a map, and lineage.py takes over.
"""

from functools import lru_cache
from itertools import combinations
from math import atan2, ceil, cos, floor, hypot, inf, pi, sin, tau

from core.action import Action
from core.constants import OCEAN_SIZE, ZONE_RADIUS
from core.depth import Depth
from core.player import Player
from core.seasons import Season
from core.snapshot import JellyfishSnapshot
from players.group5.lineage import lineage_act

# Distances are in km and velocities in km/day. Memory stores sites on a grid.
_HALF = OCEAN_SIZE / 2
_R = ZONE_RADIUS
_NURSERY, _FOOD, _DANGER = 0, 1, 2
# Memory layouts: bits for each current's direction, for each axis of the nursery
# arrow, for each axis of the food offset, and for the danger offset's x and y.
# From 9 bytes up every position gets the same number of bits and the layout
# grows a bit at a time with the memory (see _layout). Below that these are
# used, best first: with less room we first drop danger, then precision.
_SMALL_LAYOUTS = (
    (4, 8, 8, 7, 6),
    (4, 8, 8, 0, 0),
    (4, 8, 7, 0, 0),
    (3, 7, 6, 0, 0),
    (3, 6, 3, 0, 0),
)
_FINEST = 12  # Bits per axis beyond which a position is finer than we can measure.
# Bits per axis of a remembered crossing, which is only known to within a day's ride.
_RIM_BITS = 8
_WINDOWS = {_FOOD: (91, 180), _NURSERY: (271, 360)}  # summer, winter
_DEPTHS = tuple(Depth)
_SEARCH_DEPTHS = (Depth.SURFACE, Depth.SHALLOW)

_HOLD_DRIFT = 1.0  # Below this unavoidable drift (km/day) a jellyfish can hold still.
_HORIZON = 3  # Days used to steer back to a station.
# Planning a trip, a day spent in the predator zone costs as much as arriving
# this many days off schedule.
_DANGER_DAY_COST = 8.0
_ANGLE_BINS = 360
_DANGER_BERTH = 1.1  # Keep this many radii from the estimated predator center.
_ESCAPE_MARGIN = 10.0  # km; when escaping, assume we are at least this far inside.
_ESCAPE_SWING = pi * 40 / 180  # How far off the predator estimate may be.

Point = tuple[float, float]


def _wrap(offset: float) -> float:
    """Shortest signed displacement along one axis of the ocean."""
    return (offset + _HALF) % OCEAN_SIZE - _HALF


def _distance_sq(point: Point, x: float, y: float) -> float:
    dx = _wrap(point[0] - x)
    dy = _wrap(point[1] - y)
    return dx * dx + dy * dy


def _velocity(depth: Depth, sector: int, sectors: int) -> Point:
    angle = tau * (sector - 1) / sectors
    return depth.speed * sin(angle), -depth.speed * cos(angle)


# ---------------------------------------------------------------- mixing currents
# Riding current a for some days and current b for others averages to a point on
# the segment between their velocities. All mixes of four currents form the
# convex hull of the four velocity points.


def _closest_on_segment(p: Point, a: Point, b: Point) -> Point:
    dx, dy = b[0] - a[0], b[1] - a[1]
    length_sq = dx * dx + dy * dy
    t = 0.0
    if length_sq > 0:
        t = max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / length_sq))
    return a[0] + t * dx, a[1] + t * dy


def _in_triangle(p: Point, a: Point, b: Point, c: Point) -> bool:
    def side(u: Point, v: Point) -> float:
        return (v[0] - u[0]) * (p[1] - u[1]) - (v[1] - u[1]) * (p[0] - u[0])

    area = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
    if abs(area) < 1e-9:
        return False
    s1, s2, s3 = side(a, b), side(b, c), side(c, a)
    return (s1 >= 0 and s2 >= 0 and s3 >= 0) or (s1 <= 0 and s2 <= 0 and s3 <= 0)


def _mix_closest(p: Point, velocities: tuple[Point, ...]) -> Point:
    """The achievable average velocity closest to p."""
    if any(_in_triangle(p, *tri) for tri in combinations(velocities, 3)):
        return p
    return min(
        (_closest_on_segment(p, a, b) for a, b in combinations(velocities, 2)),
        key=lambda q: (q[0] - p[0]) ** 2 + (q[1] - p[1]) ** 2,
    )


def _speed_range(
    ux: float, uy: float, velocities: tuple[Point, ...]
) -> tuple[float, float]:
    """Slowest and fastest average speed along the unit heading (ux, uy).

    Both are 0 if no mix goes that way. The slowest is 0 when the mixes can
    cancel out, and otherwise the speed at which the heading enters the mixes.
    """
    low, high = inf, 0.0
    for a, b in combinations(velocities, 2):
        ex, ey = b[0] - a[0], b[1] - a[1]
        det = ex * uy - ux * ey
        if abs(det) < 1e-12:
            continue
        # Solve s * u = a + t * (b - a) for s >= 0 and 0 <= t <= 1.
        s = (ex * a[1] - ey * a[0]) / det
        t = (ux * a[1] - uy * a[0]) / det
        if -1e-9 <= t <= 1 + 1e-9 and s >= 0:
            low, high = min(low, s), max(high, s)
    if high == 0.0:
        return 0.0, 0.0
    if _mix_closest((0.0, 0.0), velocities) == (0.0, 0.0):
        low = 0.0
    return low, high


@lru_cache(maxsize=32)
def _mixes(
    compass: tuple[int, ...], sectors: int
) -> tuple[tuple[Point, ...], Point, tuple[float, ...], tuple[float, ...], Point]:
    """Velocities, slowest mix, top and lowest speed per heading, and a central mix."""
    velocities = tuple(_velocity(d, compass[d], sectors) for d in _DEPTHS)
    slowest = _mix_closest((0.0, 0.0), velocities)
    ranges = [
        _speed_range(cos(tau * i / _ANGLE_BINS), sin(tau * i / _ANGLE_BINS), velocities)
        for i in range(_ANGLE_BINS)
    ]
    top = tuple(high for _, high in ranges)
    low = tuple(low for low, _ in ranges)
    middle = (
        sum(v[0] for v in velocities) / 4,
        sum(v[1] for v in velocities) / 4,
    )
    return velocities, slowest, top, low, middle


def _travel_time(x: float, y: float, top: tuple[float, ...]) -> float:
    distance = hypot(x, y)
    if distance < 1e-9:
        return 0.0
    speed = top[round(atan2(y, x) / tau * _ANGLE_BINS) % _ANGLE_BINS]
    return distance / speed if speed > 0 else inf


def _fastest_copy(goal: Point, top: tuple[float, ...]) -> tuple[Point, float]:
    """The copy of goal on the wrapped ocean that a mix of currents reaches soonest."""
    gx, gy = _wrap(goal[0]), _wrap(goal[1])
    best, best_time = (gx, gy), inf
    for reach in (1, 2):
        for i in range(-reach, reach + 1):
            for j in range(-reach, reach + 1):
                x, y = gx + i * OCEAN_SIZE, gy + j * OCEAN_SIZE
                time = _travel_time(x, y, top)
                if time < best_time:
                    best, best_time = (x, y), time
        if best_time < inf:
            break
    return best, best_time


def _on_time_copy(
    goal: Point, days: int, velocities: tuple[Point, ...], middle: Point
) -> Point | None:
    """The nearest copy of goal reachable in exactly `days` days, if any."""
    gx, gy = _wrap(goal[0]), _wrap(goal[1])
    cx = (days * middle[0] - gx) / OCEAN_SIZE
    cy = (days * middle[1] - gy) / OCEAN_SIZE
    best, best_length = None, inf
    for i in {floor(cx), ceil(cx)}:
        for j in {floor(cy), ceil(cy)}:
            x, y = gx + i * OCEAN_SIZE, gy + j * OCEAN_SIZE
            wx, wy = x / days, y / days
            mx, my = _mix_closest((wx, wy), velocities)
            if hypot(wx - mx, wy - my) < 0.05 and hypot(x, y) < best_length:
                best, best_length = (x, y), hypot(x, y)
    return best


def _schedule(
    goal: Point,
    days: int,
    slack: int,
    top: tuple[float, ...],
    low: tuple[float, ...],
    danger: Point | None,
) -> tuple[Point, float] | None:
    """The copy of goal to head for, and how long to take, to arrive in `days` days.

    When the currents cannot cancel out, each copy of goal on the wrapped ocean
    can only be reached in a window of days: no sooner than at the fastest mix
    heading that way, and no later than at the slowest. Arriving early drifts us
    through the patch before it opens and arriving late misses its start, a day
    lost for each day off, except that up to `slack` late days cost nothing. A day
    spent crossing danger on the way costs more, so a trip may also hurry through.
    """
    gx, gy = _wrap(goal[0]), _wrap(goal[1])
    options = []
    for i in range(-2, 3):
        for j in range(-2, 3):
            x, y = gx + i * OCEAN_SIZE, gy + j * OCEAN_SIZE
            k = round(atan2(y, x) / tau * _ANGLE_BINS) % _ANGLE_BINS
            if top[k] <= 0:
                continue
            distance = hypot(x, y)
            soonest, latest = distance / top[k], distance / low[k]
            for trip in {min(max(days, soonest), latest), soonest}:
                late = max(0.0, days - trip) + max(0.0, trip - days - slack)
                options.append((late, trip, x, y, distance))
    options.sort()
    best, best_cost, exposure = None, inf, {}
    for late, trip, x, y, distance in options:
        if late >= best_cost:
            break  # Danger only adds cost, so nothing later can win.
        if (x, y) not in exposure:
            exposure[x, y] = (
                _length_in_danger(x, y, distance, danger) / distance
                if danger is not None and distance > 0
                else 0.0
            )
        cost = late + _DANGER_DAY_COST * exposure[x, y] * trip
        if cost < best_cost:
            best, best_cost = ((x, y), trip), cost
    return best


# ---------------------------------------------------------------- the map


def _pin_to_rim(x: float, y: float, px: float, py: float) -> Point:
    """We crossed a boundary at (px, py), so the center is one radius from there."""
    dx, dy = x - px, y - py
    distance = hypot(dx, dy)
    if distance == 0:
        return x, y
    return px + dx * _R / distance, py + dy * _R / distance


def _fit(prior: Point, rims: list[Point], inside: bool) -> Point | None:
    """The center that best explains the remembered crossings, if they can tell.

    Two points on the rim leave two possible centers, mirror images across the
    line through them. Take the two crossings farthest apart, and prefer the
    center that agrees with today's reading (we are at the origin), then the
    other crossings, then the earlier estimate.
    """
    rims = [
        (prior[0] + _wrap(x - prior[0]), prior[1] + _wrap(y - prior[1]))
        for x, y in rims
    ]
    pairs = [(a, b) for i, a in enumerate(rims) for b in rims[i + 1 :]]
    if not pairs:
        return None
    (ax, ay), (bx, by) = max(
        pairs, key=lambda p: hypot(p[0][0] - p[1][0], p[0][1] - p[1][1])
    )
    apart = hypot(bx - ax, by - ay)
    if apart < Depth.SURFACE.speed or apart > 2 * _R:
        return None  # Closer than a day's ride they could be the same point.
    height = (_R * _R - apart * apart / 4) ** 0.5
    mx, my = (ax + bx) / 2, (ay + by) / 2
    nx, ny = (ay - by) / apart * height, (bx - ax) / apart * height

    def doubt(c: Point) -> tuple[bool, float, float]:
        misfit = sum((hypot(c[0] - x, c[1] - y) - _R) ** 2 for x, y in rims)
        return (
            inside != (hypot(*c) <= _R),
            round(misfit),
            hypot(c[0] - prior[0], c[1] - prior[1]),
        )

    return min(((mx + nx, my + ny), (mx - nx, my - ny)), key=doubt)


def _nudge(x: float, y: float, inside: bool) -> Point:
    """Without a crossing, keep the estimate consistent with today's reading."""
    distance = hypot(x, y)
    if distance == 0 or inside == (distance <= _R):
        return x, y
    # Move the center the least that agrees: onto the circle one radius from us.
    return x * _R / distance, y * _R / distance


def _danger_cost(
    danger: Point | None, x: float, y: float, berth: float = _DANGER_BERTH * _R
) -> float:
    if danger is None:
        return 0.0
    # We saw part of a predator zone. Keep a berth around where we think it is.
    return 3 * max(0.0, berth**2 - _distance_sq(danger, x, y))


def _length_in_danger(x: float, y: float, distance: float, danger: Point) -> float:
    """How many km of the straight route from here to (x, y) lie in danger.

    A long route on the wrapped ocean can pass several copies of the danger.
    """
    if distance == 0:
        return 0.0
    ux, uy = x / distance, y / distance
    cx, cy = _wrap(danger[0]), _wrap(danger[1])
    total = 0.0
    for i in range(
        ceil((min(0.0, x) - _R - cx) / OCEAN_SIZE),
        floor((max(0.0, x) + _R - cx) / OCEAN_SIZE) + 1,
    ):
        hx = cx + i * OCEAN_SIZE
        for j in range(
            ceil((min(0.0, y) - _R - cy) / OCEAN_SIZE),
            floor((max(0.0, y) + _R - cy) / OCEAN_SIZE) + 1,
        ):
            hy = cy + j * OCEAN_SIZE
            side = hx * uy - hy * ux
            if abs(side) >= _R:
                continue
            along = hx * ux + hy * uy
            half = (_R * _R - side * side) ** 0.5
            total += max(0.0, min(distance, along + half) - max(0.0, along - half))
    return total


def _days_inside(vx: float, vy: float, cx: float, cy: float) -> float:
    """Days from now spent within one radius of (cx, cy) while riding (vx, vy)."""
    # Solve |v t - c| = R for t.
    speed_sq = vx * vx + vy * vy
    toward = vx * cx + vy * cy
    gap = cx * cx + cy * cy - _R * _R
    root = toward * toward - speed_sq * gap
    if root <= 0:
        return 0.0
    enter = (toward - root**0.5) / speed_sq
    leave = (toward + root**0.5) / speed_sq
    return max(0.0, leave - max(enter, 0.0))


def _risk(
    danger: Point | None, vx: float, vy: float, berth: float = _DANGER_BERTH * _R
) -> float:
    """Danger cost of riding (vx, vy) for one day, or for three."""
    return max(
        _danger_cost(danger, vx, vy, berth), _danger_cost(danger, 3 * vx, 3 * vy, berth)
    )


class Player5(Player):
    """Spend summer at food and spend winter capacity at a safe nursery.

    Memory is one row of bit fields: the direction of each current, an arrow to
    the nursery, where food and danger lie relative to the nursery, one bit per
    zone for whether the jellyfish was inside it yesterday (a change marks a
    boundary crossing), and then as many recent crossing points per zone as
    fit. Only the nursery arrow moves as the jellyfish drifts; everything else
    stays put, so it can be stored coarsely when memory is short. Offspring
    inherit all of it from their parent.
    """

    def __init__(self, memory_size, lifetime_days, rng):
        super().__init__(memory_size, lifetime_days, rng)
        # Born at the start of winter, would a baby die before the next winter ends?
        self._short_lived = lifetime_days < 360 + 90
        self._widths = None
        room = 8 * memory_size
        # Four directions, six position axes and three flags at  bits per
        # axis, with four bits fewer per direction, take 10 * level - 13 bits.
        level = min(_FINEST, (room + 13) // 10)
        layouts = ((level - 4,) + (level,) * 4,) if level >= 8 else _SMALL_LAYOUTS
        for compass, arrow, food, danger_x, danger_y in layouts:
            widths = (
                [compass] * 4
                + [arrow, arrow, food, food, danger_x, danger_y]
                + [1, 1, 1 if danger_x else 0]
            )
            if sum(widths) <= room:
                self._sectors = 2**compass - 1  # 0 means not sampled yet.
                # Spare room remembers recent boundary crossings, dealt out one at
                # a time to the nursery, the food and the danger.
                spare = (room - sum(widths)) // (2 * _RIM_BITS) if danger_x else 0
                self._rim_at, at = [], len(widths)
                for site in range(3):
                    count = spare // 3 + (site < spare % 3)
                    self._rim_at.append([at + 2 * k for k in range(count)])
                    at += 2 * count
                widths += [_RIM_BITS] * (2 * spare)
                self._widths = widths
                self._bytes = (sum(widths) + 7) // 8
                self._shifts = [sum(widths[:i]) for i in range(len(widths))]
                self._masks = [(1 << width) - 1 for width in widths]
                self._levels = [1 << width for width in widths]
                # Planning slow trips weeks ahead needs fine headings and a place
                # for the danger; with less, short corrective hops do better.
                self._plans = danger_x > 0
                break

    # ------------------------------------------------------------ memory codec
    def _load(self, memory: bytearray) -> list[int]:
        bits = int.from_bytes(memory[: self._bytes], "little")
        return [bits >> shift & mask for shift, mask in zip(self._shifts, self._masks)]

    def _store(self, memory: bytearray, fields: list[int]) -> None:
        bits = 0
        for value, shift in zip(fields, self._shifts):
            bits |= value << shift
        memory[: self._bytes] = bits.to_bytes(self._bytes, "little")

    def _read_point(self, fields: list[int], at: int) -> Point | None:
        """The point in fields at, at + 1; both zero means unknown."""
        x, y = fields[at], fields[at + 1]
        if x == y == 0:
            return None
        x_levels, y_levels = self._levels[at], self._levels[at + 1]
        return (
            (x - x_levels // 2) * OCEAN_SIZE / x_levels,
            (y - y_levels // 2) * OCEAN_SIZE / y_levels,
        )

    def _write_point(self, fields: list[int], at: int, point: Point | None) -> None:
        if point is None:
            fields[at] = fields[at + 1] = 0
            return
        for i, value in zip((at, at + 1), point):
            levels = self._levels[i]
            # Round at random so repeated fractional steps do not bias the map.
            cell = floor(value / OCEAN_SIZE * levels + self.rng.random())
            fields[i] = (levels // 2 + cell) % levels
        if fields[at] == fields[at + 1] == 0:
            fields[at] = 1  # Keep (0, 0) available for an unknown point.

    # ------------------------------------------------------------ decisions
    def act(self, s: JellyfishSnapshot) -> Action:
        action = self._decide(s)
        # A baby that cannot outlive its next winter can only breed before its own
        # birthday, so give it the longest wait we can: breed on our last days.
        if self._short_lived and self._days_left(s) > s.reproduction_capacity:
            return Action(action.depth, reproduce=False)
        return action

    def _days_left(self, s: JellyfishSnapshot) -> int:
        """Days left to act this year, today included."""
        return min(361 - s.day_of_year, self.lifetime_days - s.age_days)

    def _decide(self, s: JellyfishSnapshot) -> Action:
        breeding = (
            s.season in (Season.FALL, Season.WINTER) and s.reproduction_capacity > 0
        )
        if self._widths is None:
            return lineage_act(s, self.rng, breeding)

        fields = self._load(s.memory)
        fields[s.depth] = 1 + round(s.heading * self._sectors / 360) % self._sectors
        headings = tuple(fields[:4])
        target = _NURSERY if breeding else _FOOD
        sites = self._update_map(s, fields)
        self._store(s.memory, fields)
        danger = sites[_DANGER]
        if s.in_predator_zone:
            return Action(self._escape(headings, danger))

        # Sample each layer once. The currents then stay fixed for the whole run.
        if 0 in headings:
            return Action(Depth(headings.index(0)))
        center = sites[target]
        if center is None:
            return self._explore(s, danger, _mixes(headings, self._sectors)[0])
        window = _WINDOWS[target]
        if breeding and self._short_lived:
            end = s.day_of_year - 1 + self._days_left(s)
            window = (end - s.reproduction_capacity + 1, end)
        # Breeding needs only a day per offspring, so the nursery can wait for us
        # a while; every day at food counts.
        slack = 0
        if breeding:
            slack = max(0, window[1] - window[0] + 1 - s.reproduction_capacity - 10)
        mixes = _mixes(headings, self._sectors)
        depth = self._steer(s.day_of_year, window, center, danger, mixes, slack)
        return self._explore(s, danger, mixes[0]) if depth is None else Action(depth)

    def _steer(
        self,
        day: int,
        window: tuple[int, int],
        center: Point,
        danger: Point | None,
        mixes: tuple,
        slack: int = 0,
    ) -> Depth | None:
        """Today's current toward the patch at center, open for the days in window.

        Arriving up to `slack` days after the window opens costs nothing.
        """
        velocities, slowest, top, low, middle = mixes
        speed = hypot(*slowest)
        drift = speed >= _HOLD_DRIFT
        station = self._station(center, danger, slowest if drift else None)
        start, end = window
        in_season = start <= day <= end
        # We cannot keep clear of the place we are going to. If the danger estimate
        # sits that close to it, going there is also how we find out it is wrong.
        berth = _DANGER_BERTH * _R
        if danger is not None:
            berth = min(berth, _distance_sq(danger, *station) ** 0.5)

        goal = station
        if drift:
            # We cannot hold still, so ride the slowest mix along a line through
            # the station, entering at the upstream rim as the season opens.
            ux, uy = slowest[0] / speed, slowest[1] / speed
            sx, sy = station
            offset = hypot(sx - center[0], sy - center[1])
            half = 0.9 * max(0.0, _R * _R - offset * offset) ** 0.5
            lead = min(half, speed * (end - start) / 2)
            entry = (sx - ux * lead, sy - uy * lead)
            along = -(sx * ux + sy * uy)  # Our position along the line.
            goal = entry
            if in_season and -lead <= along <= half:
                # Already on the patch: keep riding from here, never back upstream.
                goal = (
                    sx + ux * along + slowest[0] * _HORIZON,
                    sy + uy * along + slowest[1] * _HORIZON,
                )

        days_left = (start - day) % 360
        if not in_season and drift and self._plans:
            # Already on the patch, and riding it out still leaves the days we need
            # once it opens: better than any trip around the ocean.
            on_patch = hypot(*center) <= 0.9 * _R and -lead <= along <= half
            need = days_left + end - start + 1 - slack
            if slack and on_patch and (half - along) / speed >= need:
                ride = (slowest[0] * _HORIZON, slowest[1] * _HORIZON)
                return self._track(ride, _HORIZON, velocities, danger, berth)
            # Arriving early would just drift past, so arrive as the season opens.
            plan = _schedule(goal, days_left, slack, top, low, danger)
            if plan is not None:
                copy, trip = plan
                days = max(1, round(trip))
                return self._track(copy, days, velocities, danger, berth)
        near = (_wrap(goal[0]), _wrap(goal[1]))
        if hypot(*near) <= _R:
            # Close by: hold around the goal, even when looping around the ocean
            # would technically reach it sooner.
            return self._track(near, _HORIZON, velocities, danger, berth)
        (gx, gy), time = _fastest_copy(goal, top)
        if time == inf:
            return None
        if not in_season and drift and time < days_left:
            # Without a plan, still arrive as the season opens if a mix lands there.
            on_time = _on_time_copy(goal, days_left, velocities, middle)
            if on_time is not None:
                return self._track(on_time, days_left, velocities, danger, berth)
        if time <= _HORIZON:
            return self._track((gx, gy), _HORIZON, velocities, danger, berth)
        if hypot(gx, gy) > _R:
            waypoint = self._detour((gx, gy), danger)
            if waypoint != (gx, gy) and _travel_time(*waypoint, top) < inf:
                gx, gy = waypoint

        # Far away: take the current that leaves the least travel time after today.
        # Near ties alternate between the currents that bracket the heading, which
        # mixes them into a heading that no single current offers.
        best_depth, best_score = None, inf
        for depth, (vx, vy) in zip(_DEPTHS, velocities):
            score = (
                _travel_time(gx - vx, gy - vy, top)
                + _risk(danger, vx, vy, berth) / 1000
            )
            if score < best_score:
                best_depth, best_score = depth, score
        return best_depth

    @staticmethod
    def _track(
        goal: Point,
        days: int,
        velocities: tuple[Point, ...],
        danger: Point | None,
        berth: float,
    ) -> Depth:
        """Reach goal in `days` days: hold the needed average velocity.

        Each day take the current that keeps the rest of the trip on that average.
        With a countdown the leftover error feeds into the next day's choice.
        """
        gx, gy = goal
        wx, wy = _mix_closest((gx / days, gy / days), velocities)
        rest_x, rest_y = gx - (days - 1) * wx, gy - (days - 1) * wy
        best_depth, best_score = Depth.DEEP, inf
        for depth, (vx, vy) in zip(_DEPTHS, velocities):
            score = (rest_x - vx) ** 2 + (rest_y - vy) ** 2
            score += _risk(danger, vx, vy, berth)
            if score < best_score:
                best_depth, best_score = depth, score
        return best_depth

    @staticmethod
    def _station(center: Point, danger: Point | None, drift: Point | None) -> Point:
        """Where to sit (or which line to ride) so the patch stays clear of danger."""
        if danger is None:
            return center
        dx, dy = _wrap(center[0] - danger[0]), _wrap(center[1] - danger[1])
        if drift is None:
            # Holding still: aim for the half of the patch facing away from danger.
            separation = hypot(dx, dy)
            clearance = 1.25 * _R - separation
            if separation == 0 or clearance <= 0:
                return center
            shift = min(clearance, 0.55 * _R) / separation
            return center[0] + dx * shift, center[1] + dy * shift
        # Drifting: slide the ride line sideways until it clears the danger disk.
        speed = hypot(*drift)
        nx, ny = -drift[1] / speed, drift[0] / speed
        lateral = dx * nx + dy * ny
        need = 1.1 * _R - abs(lateral)
        if need <= 0:
            return center
        shift = min(need, 0.6 * _R) * (1 if lateral >= 0 else -1)
        return center[0] + nx * shift, center[1] + ny * shift

    @staticmethod
    def _detour(goal: Point, danger: Point | None) -> Point:
        """If the direct route cuts across danger, skirt its edge on the goal's side."""
        if danger is None:
            return goal
        gx, gy = goal
        length_sq = gx * gx + gy * gy
        if length_sq == 0:
            return goal
        # Use the image of the hazard nearest the middle of this wrapped route.
        hx = gx / 2 + _wrap(danger[0] - gx / 2)
        hy = gy / 2 + _wrap(danger[1] - gy / 2)
        away = hypot(hx, hy)
        # We cannot keep clear of where we already are, or of where we are going.
        berth = min(_DANGER_BERTH * _R, away, hypot(gx - hx, gy - hy))
        along = (hx * gx + hy * gy) / length_sq
        if not 0 < along < 1 or hypot(hx - along * gx, hy - along * gy) >= berth:
            return goal
        # Aim at the point where a straight line from here just touches the berth,
        # on the side the goal is on. Repeating this each day slides around the edge.
        reach = (away * away - berth * berth) ** 0.5
        side = 1 if hx * gy - hy * gx > 0 else -1
        cos_a, sin_a = reach / away, side * berth / away
        ux, uy = hx / away, hy / away
        return (
            reach * (ux * cos_a - uy * sin_a),
            reach * (ux * sin_a + uy * cos_a),
        )

    def _update_map(
        self, s: JellyfishSnapshot, fields: list[int]
    ) -> list[Point | None]:
        """Move the map by yesterday's drift, apply today's readings, return arrows."""
        # A baby starts where its parent spawned, before the parent's drift.
        first_turn = s.age_days == 0 or (
            s.age_days == 1 and (s.birth_year, s.birth_day_of_year) != (1, 1)
        )
        vx, vy = (0.0, 0.0) if first_turn else s.velocity
        # We crossed somewhere along yesterday's ride; take its midpoint.
        px, py = -vx / 2, -vy / 2

        sites: list[Point | None] = [None, None, None]
        nursery = drifted = None
        for site, inside in (
            (_NURSERY, s.in_breeding_zone),
            (_FOOD, s.in_feeding_zone),
            (_DANGER, s.in_predator_zone),
        ):
            at = 4 + 2 * site
            if not self._widths[at]:
                continue  # No room for this site.
            crossed = not first_turn and inside != fields[10 + site]
            fields[10 + site] = inside
            old = self._read_point(fields, at)
            moved = False
            if site != _NURSERY:
                # Food and danger are remembered relative to the nursery.
                if nursery is None:
                    continue
                if old is not None:
                    # A correction to the nursery says nothing about this site, so
                    # measure from the uncorrected nursery when the offset is fine
                    # enough to absorb the difference.
                    exact = self._widths[at] >= self._widths[4]
                    origin = drifted if exact and drifted else nursery
                    moved = origin != nursery
                    old = (_wrap(origin[0] + old[0]), _wrap(origin[1] + old[1]))
            elif old is not None and not first_turn:
                old = drifted = (_wrap(old[0] - vx), _wrap(old[1] - vy))
            before = old
            # Remembered crossings are stored relative to the uncorrected nursery.
            rim_at = self._rim_at[site]
            rim_origin = drifted or nursery or old
            rims = []
            if rim_origin is not None:
                for k in rim_at:
                    rim = self._read_point(fields, k)
                    if rim is not None:
                        rims.append(
                            (
                                _wrap(rim_origin[0] + rim[0]),
                                _wrap(rim_origin[1] + rim[1]),
                            )
                        )
            if crossed:
                rims = [(px, py)] + rims
            if old is None:
                if inside:
                    x = y = 0.0
                    if crossed:
                        # The center lies one radius from the crossing, somewhere
                        # ahead: guess straight ahead.
                        speed = hypot(vx, vy)
                        x = px + vx / speed * _R
                        y = py + vy / speed * _R
                    old = (x, y)
            elif not first_turn:
                x, y = old
                refuted = inside != (hypot(x, y) <= _R)
                fit = _fit(old, rims, inside) if crossed or refuted else None
                if fit is not None and (crossed or inside == (hypot(*fit) <= _R)):
                    # The remembered crossings settle where the center is.
                    old = fit
                elif crossed:
                    old = _pin_to_rim(x, y, px, py)
                else:
                    old = _nudge(x, y, inside)
            if site == _NURSERY:
                nursery = old
                self._write_point(fields, at, old)
            elif old != before or moved:
                # Offsets only change when a reading moved the site.
                offset = old and (
                    _wrap(old[0] - nursery[0]),
                    _wrap(old[1] - nursery[1]),
                )
                self._write_point(fields, at, offset)
            if rim_at and nursery is not None and (crossed or nursery != rim_origin):
                for i, k in enumerate(rim_at):
                    rim = rims[i] if i < len(rims) else None
                    offset = rim and (
                        _wrap(rim[0] - nursery[0]),
                        _wrap(rim[1] - nursery[1]),
                    )
                    self._write_point(fields, k, offset)
            sites[site] = old
        return sites

    def _escape(self, headings: tuple[int, ...], danger: Point | None) -> Depth:
        """Take the current that leaves the danger disk soonest in the worst case.

        We know we are inside, so the center is within one radius. The estimate may
        be off by tens of degrees, so score each current against the estimate and
        against two copies swung 40 degrees either way around the nearest rim
        point. Backing out the way we came in does well under all three.
        """
        if danger is None:
            return Depth.SURFACE
        cx, cy = _wrap(danger[0]), _wrap(danger[1])
        distance = hypot(cx, cy)
        if distance == 0:
            return Depth.SURFACE
        ux, uy = cx / distance, cy / distance
        distance = min(distance, _R - _ESCAPE_MARGIN)
        rim_x, rim_y = ux * (distance - _R), uy * (distance - _R)
        centers = [
            (
                rim_x + _R * (ux * cos(a) - uy * sin(a)),
                rim_y + _R * (ux * sin(a) + uy * cos(a)),
            )
            for a in (0.0, _ESCAPE_SWING, -_ESCAPE_SWING)
        ]
        best_depth, best_days = Depth.SURFACE, inf
        for depth in _DEPTHS:
            if headings[depth]:
                vx, vy = _velocity(depth, headings[depth], self._sectors)
                days = max(_days_inside(vx, vy, x, y) for x, y in centers)
                if days < best_days:
                    best_depth, best_days = depth, days
        return best_depth

    def _explore(
        self,
        s: JellyfishSnapshot,
        danger: Point | None = None,
        velocities: tuple[Point, ...] | None = None,
    ) -> Action:
        # Ride one of the two fastest currents for a while: they cover the most
        # water, and a long straight ride covers new water.
        depth = s.depth
        if s.depth not in _SEARCH_DEPTHS or self.rng.randrange(12) == 0:
            depth = self.rng.choice(_SEARCH_DEPTHS)
        if danger is not None and _risk(danger, *velocities[depth]) > 0:
            # That ride leads into the danger we know about; take the safer one.
            depth = min(_SEARCH_DEPTHS, key=lambda d: _risk(danger, *velocities[d]))
        return Action(depth)
