"""Zone-center constraints, inspired by Group 2's candidate-center maps.

Each 200-byte bitmap describes possible centers on a 25 km grid. Unlike a
circle fitted to sampled border positions, both positive and negative readings
constrain the map without pretending that a crossing occurred at a day's end.
Only pure geometric masks are cached; observations live in jellyfish memory.
"""

from functools import lru_cache
from math import atan2, cos, hypot, pi, sin

from players.group9.navigation import Point, delta

GRID = 40
CELL = 25.0
MAP_BYTES = GRID * GRID // 8
TOLERANCE = 36.0  # both the observed point and candidate center are grid-rounded
COSINES = tuple(cos(2 * pi * index / GRID) for index in range(GRID))
SINES = tuple(sin(2 * pi * index / GRID) for index in range(GRID))


@lru_cache(maxsize=3200)
def observation_mask(column: int, row: int, inside: bool) -> int:
    mask = 0
    for y in range(GRID):
        for x in range(GRID):
            separation = hypot(
                delta(column * CELL, x * CELL), delta(row * CELL, y * CELL)
            )
            if (
                (separation <= 200 + TOLERANCE)
                if inside
                else (separation >= 200 - TOLERANCE)
            ):
                mask |= 1 << (y * GRID + x)
    return mask


def mask_at(position: Point, inside: bool) -> int:
    return observation_mask(
        round(position[0] / CELL) % GRID, round(position[1] / CELL) % GRID, inside
    )


def center_of_candidates(candidates: int) -> Point:
    x_cosine = x_sine = y_cosine = y_sine = 0.0
    while candidates:
        bit = candidates & -candidates
        row, column = divmod(bit.bit_length() - 1, GRID)
        x_cosine += COSINES[column]
        x_sine += SINES[column]
        y_cosine += COSINES[row]
        y_sine += SINES[row]
        candidates ^= bit
    return (
        atan2(x_sine, x_cosine) * 1000 / (2 * pi) % 1000,
        atan2(y_sine, y_cosine) * 1000 / (2 * pi) % 1000,
    )


def refine_map(memory: bytearray, offset: int, position: Point, inside: bool) -> Point:
    previous = int.from_bytes(memory[offset : offset + MAP_BYTES], "little")
    narrowed = previous & mask_at(position, inside)
    # Consistent readings must never erase the true grid cell. Keep the old
    # constraints if numerical noise or an inherited error contradicts them.
    if not narrowed:
        narrowed = previous
    if narrowed != previous:
        memory[offset : offset + MAP_BYTES] = narrowed.to_bytes(MAP_BYTES, "little")
    return center_of_candidates(narrowed)
