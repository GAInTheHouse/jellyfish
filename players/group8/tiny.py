"""Strategy for memories too small to track position (1-2 bytes).

Feeding comes first, so most of byte 0 is about reaching and holding a zone:

    bits 0-1  brake depth: mixed with the deep current to stay inside a zone
    bits 2-5  two depths to mix while looking for the feeding zone
    bits 6-7  depth to favour while travelling to the breeding zone (1 byte)

With 2 bytes, byte 1 holds two depths for the trip to the breeding zone
and a rough count of days spent without reaching the target. A jellyfish that
stays lost too long picks a new route for that trip.
Founders start random; children copy their parent, with occasional mutations,
so combinations that keep feeding (and so breeding) spread.
"""

from __future__ import annotations

import random

from core.action import Action
from core.constants import CURRENT_SPEEDS
from core.depth import Depth
from core.seasons import Season
from core.snapshot import JellyfishSnapshot

MUTATION_CHANCE = 0.05
BREED_BIAS = 0.7  # with one byte, otherwise wander at random
PATIENCE_DAYS = 90  # days lost, on average, before trying a new route
PATIENCE_STEPS = 15  # the counter has four bits, so it advances by chance


def act(s: JellyfishSnapshot, rng: random.Random, newborn: bool, founder: bool):
    memory = s.memory
    if founder:
        for i in range(len(memory)):
            memory[i] = rng.getrandbits(8)
    elif newborn:
        for i in range(min(2, len(memory))):
            for start in range(0, 8 if i == 0 else 4, 2):
                if rng.random() < MUTATION_CHANCE:
                    memory[i] ^= rng.randrange(1, 4) << start
    if (founder or newborn) and len(memory) > 1:
        memory[1] &= 0x0F

    to_breed = s.season in (Season.FALL, Season.WINTER) and s.reproduction_capacity > 0
    arrived = s.in_breeding_zone if to_breed else s.in_feeding_zone
    if len(memory) > 1:
        count_lost_days(memory, arrived, to_breed, rng)

    if s.in_predator_zone:
        return Action(Depth.SURFACE)
    if arrived:
        return Action(Depth(hold(memory[0] & 3, rng)))
    if not to_breed:
        return Action(Depth(mix(memory[0] >> 2, rng)))
    if len(memory) > 1:
        return Action(Depth(mix(memory[1], rng)))
    favoured = memory[0] >> 6
    depth = favoured if rng.random() < BREED_BIAS else rng.randrange(4)
    return Action(Depth(depth))


def count_lost_days(
    memory: bytearray, arrived: bool, to_breed: bool, rng: random.Random
) -> None:
    """Track time away from the target; replace a route that is not working."""
    count = memory[1] >> 4
    if arrived:
        count = 0
    elif rng.random() < PATIENCE_STEPS / PATIENCE_DAYS:
        count += 1
    if count >= PATIENCE_STEPS:
        count = 0
        if to_breed:
            memory[1] = rng.getrandbits(4)
        else:
            memory[0] = memory[0] & 0b11000011 | rng.getrandbits(4) << 2
    memory[1] = memory[1] & 0x0F | count << 4


def mix(pair: int, rng: random.Random) -> int:
    """One of the two depths packed into the low four bits of `pair`."""
    return pair & 3 if rng.random() < 0.5 else (pair >> 2) & 3


def hold(brake: int, rng: random.Random) -> int:
    """Ride deep, using `brake` just often enough to cancel it if opposed."""
    deep = CURRENT_SPEEDS[Depth.DEEP]
    if rng.random() < deep / (deep + CURRENT_SPEEDS[brake]):
        return brake
    return int(Depth.DEEP)
