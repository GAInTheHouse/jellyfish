"""Strategies for memories too small for a map (1-3 bytes).

With no room for a position, a jellyfish can only react to what it senses.
What it *can* keep is which current found each zone. Lineages whose choice
works have young, and those young inherit it. (Random mutation at birth was
tried and lost: 25 vs 70 mean population over 12 oceans.)
"""

from __future__ import annotations

from core.action import Action
from core.depth import Depth
from core.seasons import Season
from core.snapshot import JellyfishSnapshot

ACTIONS = tuple(Action(d) for d in Depth)
SURFACE, DEEP = ACTIONS[0], ACTIONS[3]


def seasonal(s: JellyfishSnapshot) -> Action:
    """Sit (slowest current) where we need to be, race (fastest) otherwise."""
    if s.in_predator_zone:
        return SURFACE
    if s.season == Season.SUMMER and not s.in_feeding_zone:
        return SURFACE
    if s.season == Season.WINTER and s.reproduction_capacity and not s.in_breeding_zone:
        return SURFACE
    return DEEP


class Tiny:
    """Seasonal pacing that learns which current finds each zone."""

    def __init__(self, memory_size: int, rng):
        self.rng = rng
        self.size = memory_size

    def act(self, s: JellyfishSnapshot) -> Action:
        return self.learn(s)

    # ------------------------------------------------------------ learn
    def learn(self, s: JellyfishSnapshot) -> Action:
        """Seasonal pacing, but each jellyfish remembers which current found
        each zone, and tries another after LIMIT fruitless days of looking.
        Byte 0: bits 0-1 food depth, 2-3 home depth, 4-7 days spent looking
        (in units of STEP days). The young inherit the depths that worked."""
        mem = s.memory
        b = mem[0]
        if s.age_days == 1 and not (s.birth_year == 1 and s.birth_day_of_year == 1):
            b &= 0x0F  # newborn: keep the genes, reset the counter
        feed_d, home_d, count = b & 3, (b >> 2) & 3, b >> 4
        if s.in_predator_zone:
            act = SURFACE
            looking = None
        elif s.season == Season.SUMMER and not s.in_feeding_zone:
            looking = "feed"
        elif (
            s.season == Season.WINTER
            and s.reproduction_capacity
            and not s.in_breeding_zone
        ):
            looking = "home"
        else:
            looking = None
            act = DEEP
        if looking is None:
            if s.in_feeding_zone or s.in_breeding_zone:
                count = 0
        else:
            if s.day_of_year % STEP == 0:
                count += 1
            if count * STEP >= LIMIT:
                count = 0
                if looking == "feed":
                    feed_d = NEXT[feed_d]
                else:
                    home_d = NEXT[home_d]
            act = ACTIONS[feed_d if looking == "feed" else home_d]
        mem[0] = feed_d | (home_d << 2) | (min(count, 15) << 4)
        return act


STEP = 4  # days per tick of the looking-counter
LIMIT = 48  # days of fruitless looking before trying another current
NEXT = (1, 2, 0, 0)  # surface -> shallow -> medium -> surface
