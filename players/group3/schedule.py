"""When to leave one zone so the arrival matches the season.

Winter breeding starts on day 271. Summer feeding starts on day 91. A trip
departs ``travel_days + margin`` before that date, and only if arriving still
leaves the jellyfish inside the season's deadline.
"""

from __future__ import annotations

WINTER_START_DAY = 271
SUMMER_START_DAY = 91
LAST_DAY_OF_SUMMER = 180
LAST_DAY_OF_WINTER = 360
ARRIVAL_MARGIN_DAYS = 5
ARRIVAL_MARGIN_DAYS_FEEDING = 2  # Arrive earlier for feeding to maximize eat days


def scheduled_departure_day(
    travel_days: int, target_day: int, margin: int = ARRIVAL_MARGIN_DAYS
) -> int:
    """Day of year to leave so we arrive ``margin`` days before ``target_day``.

    The result can be less than 1. That means the departure falls in the
    previous year (day ``360 + result``).
    """
    return target_day - travel_days - margin


def should_depart(
    day_of_year: int,
    travel_days: int,
    target_day: int,
    deadline_day: int,
    margin: int = ARRIVAL_MARGIN_DAYS,
    days_needed_after_arrival: int = 0,
) -> bool:
    """True when today is on or after the scheduled departure and the deadline holds.

    ``target_day`` and ``deadline_day`` belong to the same season. If the
    scheduled day is in the previous year, a jellyfish still in that previous
    year may leave; one that has already missed it leaves only while the
    deadline is still reachable.
    """
    departure = scheduled_departure_day(travel_days, target_day, margin)
    needed = travel_days + days_needed_after_arrival
    if departure >= 1:
        if day_of_year > deadline_day:
            return False
        if day_of_year + needed > deadline_day:
            return False
        return day_of_year >= departure

    previous_year_departure = LAST_DAY_OF_WINTER + departure
    if day_of_year >= previous_year_departure:
        days_left_this_year = LAST_DAY_OF_WINTER - day_of_year
        return needed <= days_left_this_year + deadline_day
    if 1 <= day_of_year <= deadline_day:
        return day_of_year + needed <= deadline_day
    return False


def should_leave_for_breeding(
    day_of_year: int, travel_days: int, reproduction_capacity: int
) -> bool:
    """Leave the feeding zone only with offspring to deliver, and only on time."""
    if reproduction_capacity < 1:
        return False
    return should_depart(
        day_of_year,
        travel_days,
        WINTER_START_DAY,
        LAST_DAY_OF_WINTER,
        ARRIVAL_MARGIN_DAYS,
        days_needed_after_arrival=reproduction_capacity,
    )


def should_leave_for_feeding(day_of_year: int, travel_days: int) -> bool:
    """Leave the breeding zone so arrival is just before summer feeding."""
    return should_depart(
        day_of_year,
        travel_days,
        SUMMER_START_DAY,
        LAST_DAY_OF_SUMMER,
        ARRIVAL_MARGIN_DAYS_FEEDING,
    )
