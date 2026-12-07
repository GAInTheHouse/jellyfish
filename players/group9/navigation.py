"""Current combinations and daily exposure on the 1000 km torus.

Group 9 uses north-positive relative Y coordinates throughout these helpers.
"""

from collections.abc import Iterator, Sequence
from itertools import chain, combinations, product
from math import ceil, floor, hypot, sqrt

Point = tuple[float, float]
Route = tuple[int, int, int, int]

SIZE = 1000.0
RADIUS = 200.0
PREDATOR_DAY_COST = 35.0


def delta(start: float, end: float) -> float:
    return (end - start + SIZE / 2) % SIZE - SIZE / 2


def distance(first: Point, second: Point) -> float:
    return hypot(delta(first[0], second[0]), delta(first[1], second[1]))


def exposure(position: Point, velocity: Point, days: int, predator: Point) -> int:
    """Count risky future start positions, including torus wrap crossings."""
    return sum(
        distance(
            (position[0] + day * velocity[0], position[1] + day * velocity[1]), predator
        )
        < RADIUS + 15
        for day in range(1, days + 1)
    )


def direct_routes(
    position: Point, center: Point, velocities: Sequence[Point]
) -> Iterator[tuple[int, float, Route]]:
    """Find whole-day passes through the interior, even with parallel currents."""
    dx, dy = delta(position[0], center[0]), delta(position[1], center[1])
    radius_sq = (RADIUS - 40) ** 2
    for wrap_x, wrap_y in product(range(-2, 3), repeat=2):
        x, y = dx + wrap_x * SIZE, dy + wrap_y * SIZE
        for depth, (vx, vy) in enumerate(velocities):
            speed_sq = vx * vx + vy * vy
            if speed_sq == 0:
                continue
            # Intersect the current's line with a smaller disk around the target.
            cross = x * vy - y * vx
            chord_sq = radius_sq - cross * cross / speed_sq
            if chord_sq < 0:
                continue
            mid = (x * vx + y * vy) / speed_sq
            half = sqrt(chord_sq / speed_sq)
            first, last = max(1, ceil(mid - half)), min(255, floor(mid + half))
            if first <= last:
                for days in (first, (first + last) // 2, last):
                    yield days, 0.0, (depth, days, depth, 0)


def rounded_routes(
    position: Point, target: Point, velocities: Sequence[Point]
) -> Iterator[tuple[int, float, Route]]:
    """Solve for two currents at 25 torus images and round to whole days."""
    dx, dy = delta(position[0], target[0]), delta(position[1], target[1])
    for wrap_x, wrap_y in product(range(-2, 3), repeat=2):
        target_x, target_y = dx + wrap_x * SIZE, dy + wrap_y * SIZE
        for first, second in combinations(range(4), 2):
            ax, ay = velocities[first]
            bx, by = velocities[second]
            determinant = ax * by - ay * bx
            if abs(determinant) < 1e-7:
                continue
            first_days = (target_x * by - target_y * bx) / determinant
            second_days = (ax * target_y - ay * target_x) / determinant
            if min(first_days, second_days) < -0.5:
                continue
            first_days, second_days = (
                max(0, round(first_days)),
                max(0, round(second_days)),
            )
            total = first_days + second_days
            if total == 0 or max(first_days, second_days) > 255:
                continue
            error = hypot(
                first_days * ax + second_days * bx - target_x,
                first_days * ay + second_days * by - target_y,
            )
            if error <= 30:
                yield total, error, (first, first_days, second, second_days)


def travel_plan(
    position: Point,
    center: Point,
    velocities: Sequence[Point],
    predator: Point | None = None,
    *,
    deadline: int | None = None,
) -> Route | None:
    """Find a route whose arrival leaves room for error in the zone estimate."""
    anchor = safe_anchor(center, predator)
    dx, dy = delta(center[0], position[0]), delta(center[1], position[1])
    scale = 100 / (hypot(dx, dy) or 1)
    dx, dy = (dx * scale, dy * scale) if dx or dy else (100, 0)
    targets = (
        anchor,
        (center[0] + dx, center[1] + dy),
        (center[0] - dx, center[1] - dy),
        (center[0] - dy, center[1] + dx),
        (center[0] + dy, center[1] - dx),
    )
    candidates: dict[Route, float] = {}
    routes = chain(
        direct_routes(position, center, velocities),
        *(rounded_routes(position, target, velocities) for target in targets),
    )
    for total, error, route in routes:
        first, days_a, second, days_b = route
        if days_a == 0:
            route = (second, days_b, second, 0)
        elif days_b == 0:
            route = (first, days_a, first, 0)
        ax, ay = velocities[first]
        bx, by = velocities[second]
        end = (
            position[0] + days_a * ax + days_b * bx,
            position[1] + days_a * ay + days_b * by,
        )
        inset = distance(end, center)
        # Keep at least 35 km for map error even after rounding the route.
        if inset > RADIUS - 35:
            continue
        clearance = distance(end, predator) if predator is not None else SIZE
        if clearance < RADIUS + 35:
            continue
        lateness = max(0, total - deadline) if deadline is not None else 0
        score = total + 3 * lateness + inset / 100 + error / 100
        candidates[route] = min(score, candidates.get(route, float("inf")))

    if not candidates:
        return None
    ranked = sorted(candidates, key=candidates.__getitem__)
    if predator is None:
        return ranked[0]

    best_route, best_score = None, float("inf")
    for route in ranked[:16]:
        lower_bound = candidates[route]
        if lower_bound >= best_score:
            break
        first, first_days, second, second_days = route
        orders = (route,)
        if second_days:
            orders += ((second, second_days, first, first_days),)
        for a, days_a, b, days_b in orders:
            midpoint = (
                position[0] + days_a * velocities[a][0],
                position[1] + days_a * velocities[a][1],
            )
            risky_days = exposure(position, velocities[a], days_a, predator)
            risky_days += exposure(midpoint, velocities[b], days_b, predator)
            score = lower_bound + PREDATOR_DAY_COST * risky_days
            if score < best_score:
                best_route, best_score = (a, days_a, b, days_b), score
    return best_route


def safe_anchor(target: Point, predator: Point | None) -> Point:
    """Stay within the useful disk while moving away from overlapping danger."""
    if predator is None:
        return target
    dx, dy = delta(predator[0], target[0]), delta(predator[1], target[1])
    separation = hypot(dx, dy)
    if separation == 0 or separation >= RADIUS + 30:
        return target
    offset = min(140, RADIUS + 30 - separation) / separation
    return ((target[0] + dx * offset) % SIZE, (target[1] + dy * offset) % SIZE)
