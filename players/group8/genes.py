"""Heritable behaviour. Offspring copy their parent's genes and may mutate them,
so settings that lead to more offspring spread through the population."""

from __future__ import annotations

import random
from dataclasses import dataclass

# Each gene is 2 bits. The first option is the default: founders start with it
# (zeroed memory), as do tiers that have no room for that gene.
MARGIN_DAYS = (15, 5, 40, -25)  # days ahead of a deadline; negative is late
PREDATOR_WEIGHT = (30.0, 10.0, 60.0, 120.0)  # days of travel one risky day is worth
AIM_DEPTH = (0.5, 0.25, 0.7, 0.85)  # how far inside the zone to aim (x radius)
OPTIONS = (MARGIN_DAYS, PREDATOR_WEIGHT, AIM_DEPTH)

MUTATION_CHANCE = 0.15
# With a single bit there is one choice: cautious (the defaults) or bold, which
# accepts more predator risk and a late arrival.
BOLD_MARGIN_DAYS = -25
BOLD_PREDATOR_WEIGHT = 10.0


@dataclass(frozen=True)
class Traits:
    margin: int
    predator_weight: float
    aim: float


def decode(genes: int, width: int) -> Traits:
    if width == 1 and genes & 1:
        return Traits(BOLD_MARGIN_DAYS, BOLD_PREDATOR_WEIGHT, AIM_DEPTH[0])
    if width == 1:
        genes = width = 0
    values = []
    for index, options in enumerate(OPTIONS):
        present = width >= 2 * index + 1
        raw = (genes >> (2 * index)) & 3 if present else 0
        raw &= (1 << max(0, min(2, width - 2 * index))) - 1
        values.append(options[raw])
    return Traits(*values)


def mutate(genes: int, width: int, rng: random.Random) -> int:
    for start in range(0, width, 2):
        if rng.random() < MUTATION_CHANCE:
            genes ^= rng.randrange(1, 4) << start
    return genes & ((1 << width) - 1)
