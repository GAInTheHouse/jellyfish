
"""Seasonal loop optimization

Plan a complete migration cycle between feeding and breeding zones.

The planner evaluates interior zone destinations, seasonal deadlines,
current combinations and cumulative predator exposure.

All planning is temporary. No additional persistent memory is required.
"""

from __future__ import annotations

from dataclasses import dataclass
from math import hypot, inf

from core.constants import (
    DAYS_PER_YEAR,
    PREDATION_PROBABILITY,
    ZONE_RADIUS,
)

from players.group8.navigation import (
    EPS,
    Route,
    Vector,
    Velocities,
    advance,
    distance,
    dwell,
    greedy,
    min_drift,
    plan,
    plan_to_zone,
    zone_candidates,
)


FIRST_SUMMER_DAY = 91
FIRST_WINTER_DAY = 271

BREED_CENTER: Vector = (0.0, 0.0)

# Candidate search configuration.
CANDIDATE_COUNT = 8
MAX_CANDIDATES = 6
ZONE_MARGIN = 30.0

# Loop scoring configuration.
MIN_PREDATOR_WEIGHT = 30.0
RETURN_WEIGHT = 0.75
SURVIVAL_WEIGHT = 100.0
LATE_WEIGHT = 5.0
EARLY_WEIGHT = 0.15
TRAVEL_WEIGHT = 0.05

# Maximum time spent simulating movement inside a zone.
MAX_DWELL_DAYS = 90

# Limit expensive detour searches.
MAX_DETOUR_CANDIDATES = 2


@dataclass(frozen=True)
class CyclePlan:
    """A complete two-stage seasonal migration plan."""

    outbound: Route
    inbound: Route | None

    destination: Vector
    return_destination: Vector

    departure: Vector

    outbound_days: float
    inbound_days: float
    dwell_days: int

    predator_days: float
    survival: float

    score: float

    @property
    def depth(self) -> int:
        return self.outbound.depth

    @property
    def days(self) -> float:
        return self.outbound_days


def days_until(day: int, target: int) -> int:
    """Number of days until a target day of the yearly cycle."""

    return (target - day) % DAYS_PER_YEAR


def seasonal_deadline(
    day: int,
    to_breed: bool,
) -> float:
    """Desired arrival time for the current migration.

    Once the productive season has started, arrive as soon as possible.
    """

    if to_breed:
        if day >= FIRST_WINTER_DAY:
            return 0.0

        return float(
            FIRST_WINTER_DAY - day
        )

    if FIRST_SUMMER_DAY <= day < FIRST_SUMMER_DAY + 90:
        return 0.0

    return float(
        days_until(day, FIRST_SUMMER_DAY)
    )


def survival_probability(
    predator_days: float,
) -> float:
    """Estimated probability of surviving predator exposure."""

    return (
        1.0 - PREDATION_PROBABILITY
    ) ** max(0.0, predator_days)


def arrival_penalty(
    actual: float,
    desired: float,
) -> float:
    """Penalize late arrivals more heavily than early arrivals."""

    late = max(0.0, actual - desired)
    early = max(0.0, desired - actual)

    return (
        LATE_WEIGHT * late
        + EARLY_WEIGHT * early
    )


def _candidate_points(
    center: Vector,
    reference: Vector,
    next_center: Vector,
    velocities: Velocities,
    pred: Vector | None,
) -> list[Vector]:
    """Select useful zone points before expensive route evaluation.

    Favor points that are easy to reach, safe from predators,
    useful for the next migration and resistant to unavoidable drift.
    """

    candidates = zone_candidates(
        center=center,
        pred=pred,
        reference=reference,
        count=CANDIDATE_COUNT,
        margin=ZONE_MARGIN,
    )

    drift = min_drift(velocities)
    drift_speed = hypot(*drift)

    if drift_speed > EPS:
        radius = ZONE_RADIUS - ZONE_MARGIN

        upstream = advance(
            center,
            (
                -drift[0] / drift_speed,
                -drift[1] / drift_speed,
            ),
            radius,
        )

        if (
            pred is None
            or distance(upstream, pred) > ZONE_RADIUS + 20.0
        ):
            candidates.append(upstream)

    candidates = list(dict.fromkeys(candidates))

    def score(point: Vector) -> float:
        value = distance(reference, point)

        # Account for the return journey.
        value += 0.6 * distance(point, next_center)

        # Prefer safe points.
        if pred is not None:
            clearance = distance(point, pred) - ZONE_RADIUS

            if clearance < 20.0:
                value += 500.0 + 5.0 * abs(clearance)

        # If hovering is impossible, favor upstream arrivals.
        if drift_speed > EPS:
            after = advance(point, drift, 5.0)

            value += 0.5 * distance(after, center)

        return value

    candidates.sort(key=score)

    return candidates[:MAX_CANDIDATES]


def _simulate_dwell(
    start: Vector,
    center: Vector,
    next_center: Vector,
    velocities: Velocities,
    pred: Vector | None,
    duration: int,
) -> tuple[Vector, int, float]:
    """Estimate movement while remaining inside a productive zone.

    Returns:
        final position
        number of days spent inside the productive zone
        estimated predator exposure
    """

    pos = start
    productive_days = 0
    predator_days = 0.0

    duration = max(
        0,
        min(MAX_DWELL_DAYS, duration),
    )

    for day in range(duration):
        if distance(pos, center) <= ZONE_RADIUS:
            productive_days += 1

        if pred is not None:
            if distance(pos, pred) <= ZONE_RADIUS + 20.0:
                predator_days += 1.0

        # Gradually prepare for the next migration.
        progress = (day + 1) / max(1, duration)

        departure_weight = (
            0.15 if progress >= 0.75 else 0.0
        )

        depth = dwell(
            pos,
            center,
            velocities,
            pred,
            departure=next_center,
            departure_weight=departure_weight,
        )

        pos = advance(
            pos,
            velocities[depth],
        )

    return pos, productive_days, predator_days


def _route_to_point(
    pos: Vector,
    target: Vector,
    velocities: Velocities,
    pred: Vector | None,
    weight: float,
    deadline: float,
    allow_detours: bool = False,
) -> Route | None:
    """Calculate a timed route to a particular interior point."""

    return plan(
        pos=pos,
        aims=[target],
        velocities=velocities,
        pred=pred,
        weight=weight,
        deadline=deadline,
        allow_detours=allow_detours,
    )


def _score_cycle(
    outbound: Route,
    inbound: Route | None,
    outbound_deadline: float,
    inbound_deadline: float,
    dwell_days: int,
    productive_days: int,
    dwell_risk: float,
    weight: float,
) -> tuple[float, float, float]:
    """Score a complete migration loop.

    Lower scores are better.
    """

    inbound_days = (
        inbound.days if inbound is not None else inf
    )

    inbound_risk = (
        inbound.risk if inbound is not None else 0.0
    )

    total_risk = (
        outbound.risk
        + inbound_risk
        + dwell_risk
    )

    survival = survival_probability(total_risk)

    if inbound is None:
        return inf, total_risk, survival

    outbound_cost = arrival_penalty(
        outbound.days,
        outbound_deadline,
    )

    # Account for the full elapsed time, including dwelling.
    return_arrival = (
        outbound.days
        + dwell_days
        + inbound_days
    )

    return_cost = arrival_penalty(
        return_arrival,
        inbound_deadline,
    )

    missed_productive_days = max(
        0,
        dwell_days - productive_days,
    )

    score = (
        outbound_cost
        + RETURN_WEIGHT * return_cost
        + weight * total_risk
        + SURVIVAL_WEIGHT * (1.0 - survival)
        + LATE_WEIGHT * missed_productive_days
        + TRAVEL_WEIGHT * (
            outbound.days + inbound_days
        )
    )

    return score, total_risk, survival


def optimize_cycle(
    pos: Vector,
    feed: Vector,
    velocities: Velocities,
    day: int,
    to_breed: bool,
    pred: Vector | None = None,
    predator_weight: float = MIN_PREDATOR_WEIGHT,
    margin: float = 0.0,
) -> CyclePlan | None:
    """Find a safe, timed feeding-breeding migration loop.

    If to_breed is True:
        current position -> breeding -> feeding

    Otherwise:
        current position -> feeding -> breeding

    Only the first depth is executed. The loop can be recalculated
    after the next observation.
    """

    if not velocities:
        return None

    breed = BREED_CENTER

    destination_center = breed if to_breed else feed
    return_center = feed if to_breed else breed

    weight = max(
        MIN_PREDATOR_WEIGHT,
        predator_weight,
    )

    outbound_deadline = max(
        0.0,
        seasonal_deadline(day, to_breed) - margin,
    )

    # Feeding and breeding seasons begin 180 days apart.
    next_season_day = (
        FIRST_SUMMER_DAY
        if to_breed
        else FIRST_WINTER_DAY
    )

    inbound_deadline = float(
        days_until(day, next_season_day)
    )

    if inbound_deadline <= outbound_deadline:
        inbound_deadline += DAYS_PER_YEAR

    inbound_deadline = max(
        outbound_deadline,
        inbound_deadline - margin,
    )

    candidates = _candidate_points(
        center=destination_center,
        reference=pos,
        next_center=return_center,
        velocities=velocities,
        pred=pred,
    )

    # Stage 1: calculate promising outbound routes.
    outbound_routes: list[Route] = []

    for target in candidates:
        route = _route_to_point(
            pos=pos,
            target=target,
            velocities=velocities,
            pred=pred,
            weight=weight,
            deadline=outbound_deadline,
        )

        if route is not None:
            outbound_routes.append(route)

    outbound_routes.sort(
        key=lambda route: route.cost
    )

    # Stage 2: improve risky routes with predator detours.
    if pred is not None:
        risky_routes = [
            route
            for route in outbound_routes
            if route.risk > EPS
        ]

        for route in risky_routes[:MAX_DETOUR_CANDIDATES]:
            if route.target is None:
                continue

            improved = _route_to_point(
                pos=pos,
                target=route.target,
                velocities=velocities,
                pred=pred,
                weight=weight,
                deadline=outbound_deadline,
                allow_detours=True,
            )

            if improved is not None:
                if improved.cost < route.cost:
                    outbound_routes.append(improved)

    if not outbound_routes:
        return None

    best: CyclePlan | None = None

    # Stage 3: evaluate the complete loop.
    for outbound in outbound_routes:
        arrival = outbound.target

        if arrival is None:
            continue

        if distance(arrival, destination_center) > ZONE_RADIUS:
            continue

        # Estimate how much time remains in the productive season.
        season_start = (
            FIRST_WINTER_DAY
            if to_breed
            else FIRST_SUMMER_DAY
        )

        arrival_day = (
            (day - 1 + outbound.days)
            % DAYS_PER_YEAR
        ) + 1

        season_end = season_start + 90

        if season_start <= arrival_day < season_end:
            available_dwell = int(
                season_end - arrival_day
            )
        else:
            available_dwell = 90

        # Find the fastest possible return to estimate when to leave.
        fastest_return = plan_to_zone(
            pos=arrival,
            center=return_center,
            velocities=velocities,
            pred=pred,
            weight=weight,
            count=4,
            margin=ZONE_MARGIN,
            allow_detours=False,
        )

        if fastest_return is None:
            continue

        time_available = (
            inbound_deadline
            - outbound.days
            - fastest_return.days
        )

        dwell_duration = max(
            0,
            min(
                available_dwell,
                MAX_DWELL_DAYS,
                int(time_available),
            ),
        )

        departure, productive_days, dwell_risk = (
            _simulate_dwell(
                start=arrival,
                center=destination_center,
                next_center=return_center,
                velocities=velocities,
                pred=pred,
                duration=dwell_duration,
            )
        )

        return_time = max(
            0.0,
            inbound_deadline
            - outbound.days
            - dwell_duration,
        )

        inbound = plan_to_zone(
            pos=departure,
            center=return_center,
            velocities=velocities,
            pred=pred,
            weight=weight,
            deadline=return_time,
            count=4,
            margin=ZONE_MARGIN,
            allow_detours=False,
        )

        # Try a safer return route if the direct route is risky.
        if pred is not None:
            if inbound is None or inbound.risk > EPS:
                safe_return = plan_to_zone(
                    pos=departure,
                    center=return_center,
                    velocities=velocities,
                    pred=pred,
                    weight=weight,
                    deadline=return_time,
                    count=4,
                    margin=ZONE_MARGIN,
                    allow_detours=True,
                )

                if safe_return is not None:
                    if (
                        inbound is None
                        or safe_return.cost < inbound.cost
                    ):
                        inbound = safe_return

        if inbound is None:
            continue

        score, risk, survival = _score_cycle(
            outbound=outbound,
            inbound=inbound,
            outbound_deadline=outbound_deadline,
            inbound_deadline=inbound_deadline,
            dwell_days=dwell_duration,
            productive_days=productive_days,
            dwell_risk=dwell_risk,
            weight=weight,
        )

        candidate = CyclePlan(
            outbound=outbound,
            inbound=inbound,
            destination=arrival,
            return_destination=(
                inbound.target
                if inbound.target is not None
                else return_center
            ),
            departure=departure,
            outbound_days=outbound.days,
            inbound_days=inbound.days,
            dwell_days=dwell_duration,
            predator_days=risk,
            survival=survival,
            score=score,
        )

        if best is None or candidate.score < best.score:
            best = candidate

    return best


def migration_route(
    pos: Vector,
    feed: Vector,
    velocities: Velocities,
    day: int,
    to_breed: bool,
    pred: Vector | None = None,
    predator_weight: float = MIN_PREDATOR_WEIGHT,
    margin: float = 0.0,
) -> Route:
    """Public migration interface used by player.py.

    Attempt complete loop optimization first. If no complete loop
    is available, fall back to ordinary zone navigation.
    """

    cycle = optimize_cycle(
        pos=pos,
        feed=feed,
        velocities=velocities,
        day=day,
        to_breed=to_breed,
        pred=pred,
        predator_weight=predator_weight,
        margin=margin,
    )

    if cycle is not None:
        return cycle.outbound

    center = BREED_CENTER if to_breed else feed

    deadline = max(
        0.0,
        seasonal_deadline(day, to_breed) - margin,
    )

    route = plan_to_zone(
        pos=pos,
        center=center,
        velocities=velocities,
        pred=pred,
        weight=max(
            MIN_PREDATOR_WEIGHT,
            predator_weight,
        ),
        deadline=deadline,
        count=CANDIDATE_COUNT,
        margin=ZONE_MARGIN,
    )

    if route is not None:
        return route

    return greedy(
        pos,
        center,
        velocities,
    )
