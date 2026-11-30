"""Current combinations and daily exposure on the 1000 km torus.

Group 9 uses north-positive relative Y coordinates throughout these helpers.
"""

from collections.abc import Sequence
from itertools import combinations, product
from math import hypot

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


def travel_plan(
    position: Point,
    target: Point,
    velocities: Sequence[Point],
    predator: Point | None = None,
) -> Route | None:
    """Find a two-current route; retain whole-day legs in execution order.

    Time-optimal fractional routes use at most two currents. Check rounded
    routes to 25 torus images, then score both orders of the fastest candidates.
    Each leg fits a byte; longer routes are reconsidered after shorter fallback
    rides rather than allowing near-parallel currents to produce huge plans.
    """
    dx, dy = delta(position[0], target[0]), delta(position[1], target[1])
    candidates = []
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
                candidates.append(
                    (total, error, first, first_days, second, second_days)
                )
    if not candidates:
        return None
    candidates.sort()
    if predator is None:
        return candidates[0][2:]
    best_route, best_score = None, float("inf")
    for total, error, first, first_days, second, second_days in candidates[:16]:
        for a, days_a, b, days_b in (
            (first, first_days, second, second_days),
            (second, second_days, first, first_days),
        ):
            midpoint = (
                position[0] + days_a * velocities[a][0],
                position[1] + days_a * velocities[a][1],
            )
            risky_days = exposure(position, velocities[a], days_a, predator)
            risky_days += exposure(midpoint, velocities[b], days_b, predator)
            score = total + PREDATOR_DAY_COST * risky_days + error / 100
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
