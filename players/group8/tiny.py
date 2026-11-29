"""Strategy for memories too small to track position (under 6 bytes).

Byte 0 is a route genome: two depths to mix on the way to the feeding zone
and two for the way to the breeding zone. Byte 1, if present, counts days
since the target zone was last seen, so a failing route gets replaced.
"""

from __future__ import annotations

import random

from core.action import Action
from core.depth import Depth
from core.seasons import Season
from core.snapshot import JellyfishSnapshot

MUTATION_CHANCE = 0.05
PATIENCE_DAYS = 120


def act(s: JellyfishSnapshot, rng: random.Random, newborn: bool, founder: bool):
    memory = s.memory
    if founder:
        memory[0] = rng.getrandbits(8)
    elif newborn:
        for start in range(0, 8, 2):
            if rng.random() < MUTATION_CHANCE:
                memory[0] ^= rng.randrange(1, 4) << start

    breeding_season = s.season in (Season.FALL, Season.WINTER)
    to_breed = breeding_season and s.reproduction_capacity > 0
    arrived = s.in_breeding_zone if to_breed else s.in_feeding_zone

    if len(memory) > 1:
        memory[1] = 0 if arrived else min(255, memory[1] + 1)
        if memory[1] >= PATIENCE_DAYS:
            shift = 4 if to_breed else 0
            memory[0] &= ~(0x0F << shift) & 0xFF
            memory[0] |= rng.getrandbits(4) << shift
            memory[1] = 0

    if s.in_predator_zone:
        return Action(Depth.SURFACE)
    if arrived:
        return Action(Depth.DEEP)
    route = memory[0] >> (4 if to_breed else 0)
    choice = route & 3 if rng.random() < 0.5 else (route >> 2) & 3
    return Action(Depth(choice))
