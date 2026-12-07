"""When in winter to give birth.

A jellyfish lives exactly `lifetime` days. A baby born on winter day b of
one year dies on day b + lifetime, so if that lands inside a later winter,
the baby can only breed in that winter before it dies. With S = 1 a baby
born on day 275 dies on day 275 of next winter, before it can use any of
its capacity; one born on day 340 gets days 271-339. Waiting costs nothing
the baby could have used (it cannot breed before next winter anyway), so a
parent holds its births until the earliest day that loses nothing, as long
as it still has time to give birth to all of them before it dies itself.
"""

from __future__ import annotations

from functools import lru_cache

WINTER_FIRST, WINTER_LAST = 271, 360
PARENT_SLACK = 5  # spare days the parent keeps before its own death
# A winter window this long counts fully: the baby needs a day per offspring
# plus time to arrive, and its own young will want to wait in turn.
FULL = 60.0
DISCOUNT = 0.5  # weight of each later winter
WAIT_COST = 0.004  # per day of waiting
# Only the baby's first breeding winter counts. Waiting for gains in later
# winters cost 8% at S = 3 over 1080 days (the run ends before they come),
# while S = 1 keeps its whole gain (8 B: 29 -> 3660 over 1800 days).
MAX_WINTERS = 1


def _value(b: int, lifetime: int) -> float:
    """Breeding value of a baby born on winter day b: per winter it lives
    to see, the share of its capacity it has time to use."""
    total = 0.0
    for k in range(1, MAX_WINTERS + 1):
        start = WINTER_FIRST + 360 * k - b  # days from birth to that winter
        if start >= lifetime:
            break
        window = min(90, lifetime - start)
        total += DISCOUNT ** (k - 1) * min(1.0, window / FULL)
    return total


@lru_cache(maxsize=4096)
def _earliest(latest: int, lifetime: int) -> int:
    return max(
        range(WINTER_FIRST, latest + 1),
        key=lambda b: _value(b, lifetime) - WAIT_COST * (b - WINTER_FIRST),
    )


def birth_start(doy: int, age: int, lifetime: int, capacity: int) -> int:
    """First day of this (or the coming) winter on which to give birth."""
    if capacity <= 0:
        return WINTER_FIRST
    last_alive = doy + (lifetime - age - 1)  # day of year, may run past 360
    latest = min(WINTER_LAST, last_alive - PARENT_SLACK) - capacity + 1
    if latest <= WINTER_FIRST:
        return WINTER_FIRST
    return _earliest(latest, lifetime)
