"""Candidate-centre grids: an exact zone map for jellyfish with memory to spare.

For each mapped zone the ocean (in the lineage's frame) is cut into a
size x size grid of possible centre positions, one bit per cell. A bit set
to 1 means "ruled out". Zeroed memory therefore means "anywhere is
possible", which is exactly what a founder knows on day 1.

Every daily reading rules out cells: being inside a zone puts its centre
within RADIUS of us, being outside puts it farther away. The masks for a
reading at each cell are pure geometry and cached. The centre estimate is
the (wrap-aware) mean of the cells still possible.

The grids sit in memory right after the compact fields of the layout.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import cache, lru_cache
from math import atan2, cos, hypot, pi, sin, sqrt

from players.group7.bits import BIG_LAYOUT, LAYOUTS, Layout, choose_layout
from players.group7.geometry import RADIUS, SIZE, Point

RESOLVED = 4  # this few candidates left: the map is as good as it gets


@dataclass(frozen=True)
class GridConfig:
    size: int  # cells per side
    zones: tuple[int, ...]  # Zone values mapped (FEED=0, BREED=1, PRED=2)
    offset: int  # first byte of the grids in memory

    @property
    def nbytes(self) -> int:
        return self.size * self.size // 8

    @property
    def cell(self) -> float:
        return SIZE / self.size

    def span(self, zone: int) -> tuple[int, int] | None:
        """Byte range of the zone's grid, or None if it is not mapped."""
        if zone not in self.zones:
            return None
        start = self.offset + self.zones.index(zone) * self.nbytes
        return start, start + self.nbytes


MIN_GRID = 20  # cells per side: coarser maps are not worth their memory
MAX_GRID = 40  # cells per side, finest map
MAX_PRED_GRID = 28  # finest predator-only map
MIN_BASE_FOR_PRED_GRID = 12  # bytes of compact fields worth keeping beside it


def _grid_side(free_bytes: int, maps: int, cap: int) -> int:
    """Largest side (a multiple of 4, so a map is whole bytes) of `maps`
    square bit maps that fit in free_bytes, at most cap."""
    side = 0
    s = 4
    while s <= cap and maps * s * s // 8 <= free_bytes:
        side = s
        s += 4
    return side


def memory_plan(memory_size: int) -> tuple[Layout | None, GridConfig | None]:
    """Compact layout plus the biggest grids that fit beside it.

    With room for all three maps we keep an explicit breeding centre (the
    frame never moves). Otherwise the breeding centre is the frame's origin,
    and a predator-only map is shifted along whenever the frame moves.
    Map resolution grows with memory: 1024 B -> 40 cells a side for all
    three maps, 512 B -> 36, 256 B -> 24, 128 B -> a 28-cell predator map,
    64 B -> a 20-cell predator map.
    """
    base = BIG_LAYOUT.total_bytes
    side = _grid_side(memory_size - base, 3, MAX_GRID)
    if side >= MIN_GRID:
        return BIG_LAYOUT, GridConfig(side, (0, 1, 2), base)
    for layout in LAYOUTS:
        if layout.total_bytes < MIN_BASE_FOR_PRED_GRID:
            break
        side = _grid_side(memory_size - layout.total_bytes, 1, MAX_PRED_GRID)
        if side >= MIN_GRID:
            return layout, GridConfig(side, (2,), layout.total_bytes)
    return choose_layout(memory_size), None


@lru_cache(maxsize=4)
def _base_rows(size: int, inside: bool) -> tuple[int, ...]:
    """For a reading at cell (0, 0): one bit row per dy of the cells it
    rules out. Tolerance covers snapping both us and the centre to cells."""
    cell = SIZE / size
    tol = cell * sqrt(2)
    rows = []
    for dy in range(size):
        row = 0
        for dx in range(size):
            ddx = min(dx, size - dx) * cell
            ddy = min(dy, size - dy) * cell
            d = hypot(ddx, ddy)
            if (inside and d > RADIUS + tol) or (not inside and d < RADIUS - tol):
                row |= 1 << dx
        rows.append(row)
    return tuple(rows)


@cache
def ruled_out_mask(size: int, ox: int, oy: int, inside: bool) -> int:
    """Cells ruled out by an inside / outside reading at cell (ox, oy)."""
    rows = _base_rows(size, inside)
    full = (1 << size) - 1
    mask = 0
    for y in range(size):
        row = rows[(y - oy) % size]
        rotated = ((row << ox) | (row >> (size - ox))) & full
        mask |= rotated << (size * y)
    return mask


def _cell_of(p: Point, size: int) -> tuple[int, int]:
    cell = SIZE / size
    return round(p[0] / cell) % size, round(p[1] / cell) % size


def observe(
    memory: bytearray, cfg: GridConfig, zone: int, pos: Point, inside: bool
) -> bool:
    """Apply today's reading to the zone's grid. True if it changed."""
    start, end = cfg.span(zone)
    ruled = int.from_bytes(memory[start:end], "little")
    size = cfg.size
    cell = SIZE / size
    mask = ruled_out_mask(
        size, round(pos[0] / cell) % size, round(pos[1] / cell) % size, inside
    )
    updated = ruled | mask
    if updated == ruled:
        return False  # nothing new (the usual case, so checked first)
    total = size * size
    if total - ruled.bit_count() <= RESOLVED or updated.bit_count() == total:
        return False  # already resolved, or a contradiction (keep what we had)
    memory[start:end] = updated.to_bytes(cfg.nbytes, "little")
    return True


def shift_frame(memory: bytearray, cfg: GridConfig, kx: int, ky: int) -> None:
    """The frame's origin moved by (kx, ky) whole cells: every coordinate
    dropped by that much, so move every grid's bits the same way."""
    size, full = cfg.size, (1 << cfg.size) - 1
    r = kx % size
    for zone in cfg.zones:
        start, end = cfg.span(zone)
        ruled = int.from_bytes(memory[start:end], "little")
        moved = 0
        for y in range(size):
            row = (ruled >> (size * ((y + ky) % size))) & full
            moved |= (((row >> r) | (row << (size - r))) & full) << (size * y)
        memory[start:end] = moved.to_bytes(cfg.nbytes, "little")


def _possible_cells(memory: bytearray, cfg: GridConfig, zone: int):
    start, end = cfg.span(zone)
    ruled = int.from_bytes(memory[start:end], "little")
    possible = ~ruled & ((1 << (cfg.size * cfg.size)) - 1)
    while possible:
        low = possible & -possible
        index = low.bit_length() - 1
        yield index % cfg.size, index // cfg.size
        possible ^= low


def estimate(memory: bytearray, cfg: GridConfig, zone: int) -> Point | None:
    """Wrap-aware mean of the cells that are still possible."""
    cx = sx = cy = sy = 0.0
    count = 0
    step = 2 * pi / cfg.size
    for x, y in _possible_cells(memory, cfg, zone):
        cx += cos(x * step)
        sx += sin(x * step)
        cy += cos(y * step)
        sy += sin(y * step)
        count += 1
    if not count:
        return None
    return (
        atan2(sx, cx) / (2 * pi) * SIZE % SIZE,
        atan2(sy, cy) / (2 * pi) * SIZE % SIZE,
    )
