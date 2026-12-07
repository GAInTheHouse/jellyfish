"""Group 5's policy for memories too small to map the ocean (1 to 3 bytes).

A jellyfish here cannot know where it is, so each lineage carries genes
instead of a map: which current to ride toward food, which toward the
nursery, and which brings it back in when it drifts out of a patch. Founders
draw their genes at random and a baby now and then changes one. Genes that work
feed and breed more, so they spread: over a few generations the ocean picks
them. A jellyfish never changes its own genes; giving up on a route mid-life
undid what selection had learned and did worse in our tests.

Inside its target a jellyfish rides the slowest current, deep, and drifts
toward the rim. The day it drifts out it is barely past the rim, so one day on
its return current, if that heads back against the drift, brings it straight
back in. It hovers at the rim and stays on the patch for the whole season. The
drift while holding is the same at every patch, so one return gene serves both.

The depth a jellyfish rides today is yesterday's choice, so telling "I was
holding inside yesterday" from "I am travelling" costs no memory.

Byte 0, least significant bit first, two bits per gene:
    route toward food, route toward the nursery, return current, (unused)

Byte 1, when there is one:
    bits 1..0  second current toward food, ridden on odd days (deep: none)
    bits 3..2  second current toward the nursery, likewise
"""

from __future__ import annotations

import random

from core.action import Action
from core.depth import Depth
from core.snapshot import JellyfishSnapshot

_FOOD, _NURSERY, _RETURN = 0, 1, 2  # Gene fields of byte 0.
_MOVING = (Depth.SURFACE, Depth.SHALLOW, Depth.MEDIUM)  # Deep only holds.
_HOLD = Depth.DEEP
_MUTATION = 8  # One baby in this many changes one gene.
_ACTIONS = tuple(Action(depth) for depth in Depth)


def _get(byte: int, field: int) -> int:
    return byte >> (2 * field) & 3


def _put(byte: int, field: int, value: int) -> int:
    return byte & ~(3 << (2 * field)) | value << (2 * field)


def _moving(rng: random.Random, old: int | None = None) -> int:
    return rng.choice([int(d) for d in _MOVING if int(d) != old])


def _founder(memory: bytearray, rng: random.Random) -> None:
    """Draw a founder's genes at random."""
    memory[0] = _moving(rng) | _moving(rng) << 2 | _moving(rng) << 4
    if len(memory) > 1:
        memory[1] = rng.randrange(4) | rng.randrange(4) << 2


def _mutate(memory: bytearray, rng: random.Random) -> None:
    """Change one gene at random."""
    gene = rng.randrange(5 if len(memory) > 1 else 3)
    if gene < 3:
        memory[0] = _put(memory[0], gene, _moving(rng, _get(memory[0], gene)))
    else:
        memory[1] = _put(memory[1], gene - 3, rng.randrange(4))


def lineage_act(s: JellyfishSnapshot, rng: random.Random, breeding: bool) -> Action:
    """Today's depth for a jellyfish with only a few bytes of memory."""
    memory = s.memory
    if s.age_days == 0 and (s.birth_year, s.birth_day_of_year) == (1, 1):
        _founder(memory, rng)
    elif s.age_days == 1 and s.birth_year > 1 and rng.randrange(_MUTATION) == 0:
        _mutate(memory, rng)  # A baby's first day.

    if s.in_predator_zone:
        return _ACTIONS[Depth.SURFACE]  # Fastest way out, whichever way that is.
    if s.in_breeding_zone if breeding else s.in_feeding_zone:
        return _ACTIONS[_HOLD]
    genes = memory[0]
    if s.depth == _HOLD:
        # Holding yesterday and outside today: we just drifted out. Head back.
        return _ACTIONS[_get(genes, _RETURN)]
    target = _NURSERY if breeding else _FOOD
    route = _get(genes, target)
    if len(memory) > 1 and s.day_of_year % 2:
        partner = _get(memory[1], target)
        if partner != int(_HOLD):
            route = partner
    return _ACTIONS[route]
