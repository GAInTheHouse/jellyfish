"""Shared geometry, routing, hovering, and search helpers for Group 1."""

from __future__ import annotations

from itertools import combinations, product
from math import floor
from random import Random

from core.action import Action
from core.constants import EPS, OCEAN_SIZE
from core.current import Current
from core.depth import Depth
from core.seasons import Season
from core.snapshot import JellyfishSnapshot

ACTIONS = tuple(Action(depth) for depth in Depth)  # indexed 0..3 (Surface..Deep)
PAIRS = tuple(combinations(range(4), 2))
WRAPS = tuple(product((0.0, -OCEAN_SIZE, OCEAN_SIZE), repeat=2))
DEEP_SPEED = Depth.DEEP.speed

GRID_8 = 256
HALF_8 = GRID_8 // 2
CELL_8_KM = OCEAN_SIZE / GRID_8
INV_CELL_8_KM = GRID_8 / OCEAN_SIZE

# 4-bit (16-bin) velocity table (22.5 deg resolution) — used by decommissioned Strat2B, Strat4B
VELOCITIES_16 = tuple(
    tuple(Current(depth, b * 360 / 16).velocity for b in range(16)) for depth in Depth
)

# 7-bit (127-bin) velocity table (index 0 = unknown) — used by Strat8B
VELOCITIES_127 = tuple(
    ((0.0, 0.0),) + tuple(Current(depth, b * 360 / 127).velocity for b in range(127))
    for depth in Depth
)


def displacement_8(target: int, position: int) -> float:
    """Shortest signed toroidal displacement (km) on the 256-cell grid.

    Used by: Strat8B (and decommissioned Strat4B).
    """
    return ((target - position + HALF_8) % GRID_8 - HALF_8) * CELL_8_KM


def advance_8(rng: Random, position: int, velocity: float) -> int:
    """Advance an 8-bit toroidal grid coordinate using unbiased stochastic rounding.

    Used by: Strat8B (and decommissioned Strat4B).
    """
    exact = position + velocity * INV_CELL_8_KM
    lower = floor(exact)
    return (lower + (rng.random() < exact - lower)) & 255


def seasonal_fallback(snapshot: JellyfishSnapshot) -> Action:
    """Zero-memory seasonal pacing used as fallback on collinear/one-way oceans.

    Used by: all (Strat1B, Strat8B, and decommissioned Strat2B/Strat4B).
    """
    if snapshot.in_predator_zone:
        return ACTIONS[0]
    if snapshot.season == Season.SUMMER and not snapshot.in_feeding_zone:
        return ACTIONS[0]
    if (
        snapshot.season == Season.WINTER
        and snapshot.reproduction_capacity
        and not snapshot.in_breeding_zone
    ):
        return ACTIONS[0]
    return ACTIONS[3]


def markov_lawnmower(rng: Random, depth: int) -> Action:
    """Zero-memory 2D lawnmower sweep using only today's depth (no memory bits).

    Used by: Strat1B.

    Alternate long SURFACE passes (~1 full ocean wrap)
    with short sideways lane shifts on SHALLOW or MEDIUM, using random daily
    transition probabilities so no day-counter needs to be stored in memory.
    """
    if depth == 0:  # Currently sweeping fast on SURFACE (40 km/day)
        # Stay on SURFACE ~24 days on average (~960 km ≈ 1 full 1000 km wrap),
        # then shift sideways to a new parallel lane.
        if rng.random() < (1.0 / 24.0):
            # Prefer SHALLOW (70%, 20 km/day) for faster lane shifts, but mix in
            # MEDIUM (30%, 10 km/day) in case SHALLOW runs parallel to SURFACE.
            return ACTIONS[1 if rng.random() < 0.7 else 2]
        return ACTIONS[0]

    if depth in (1, 2):  # Currently shifting lanes on SHALLOW or MEDIUM
        # Hold the shift depth ~8 days on average (~80-160 km sideways), then
        # jump back onto SURFACE to sweep the new stripe.
        if rng.random() < (1.0 / 8.0):
            return ACTIONS[0]
        return ACTIONS[depth]

    # Starting a search from DEEP (5 km/day): launch straight into a fast sweep
    # (80% SURFACE, 20% SHALLOW to immediately fan out jellyfish that rested together).
    return ACTIONS[0 if rng.random() < 0.8 else 1]


def best_deep_hover(vectors: tuple[tuple[float, float], ...], day_of_year: int) -> int:
    """Choose DEEP or an opposing depth at the optimal ratio to minimize drift inside a zone.

    Used by: decommissioned Strat2B, Strat4B.
    """
    dx3, dy3 = vectors[3]
    best_speed2 = 25.0  # DEEP alone has speed 5 km/day (speed^2 = 25)
    best_action = 3
    for layer in (2, 1, 0):  # prefer slower counter-current on ties for tight hovering
        bx, by = vectors[layer]
        if dx3 * bx + dy3 * by >= 0.0:
            continue
        rx, ry = bx - dx3, by - dy3
        denom = rx * rx + ry * ry
        if denom < EPS:
            continue
        t = max(0.0, min(1.0, -(dx3 * rx + dy3 * ry) / denom))
        vx, vy = dx3 + t * rx, dy3 + t * ry
        speed2 = vx * vx + vy * vy
        if speed2 < best_speed2:
            best_speed2 = speed2
            # Deterministic dithering to spend fraction `t` of days on `layer`
            best_action = (
                layer if floor((day_of_year + 1) * t) > floor(day_of_year * t) else 3
            )
    return best_action


def best_shift_depth(vectors: tuple[tuple[float, float], ...]) -> int:
    """Pick SHALLOW or MEDIUM whichever shifts lanes more perpendicular to SURFACE.

    Used by: decommissioned Strat2B, Strat4B.
    """
    sx, sy = vectors[0]
    a1 = abs(sx * vectors[1][1] - sy * vectors[1][0]) / 20.0
    a2 = abs(sx * vectors[2][1] - sy * vectors[2][0]) / 10.0
    return 1 if a1 >= a2 * 0.8 else 2


def best_cross_depth(vectors: tuple[tuple[float, float], ...]) -> int:
    """Pick the depth (1..3) maximizing lateral cross-product speed |v0 x vd|.

    Used by: Strat8B.
    """
    sx, sy = vectors[0]
    cross = 1
    best_area = -1.0
    for layer in (1, 2, 3):
        lx, ly = vectors[layer]
        area = abs(sx * ly - sy * lx)
        if area > best_area:
            best_area = area
            cross = layer
    return cross


def route_lp(
    vectors: tuple[tuple[float, float], ...], dx: float, dy: float, inside: bool
) -> int:
    """Minimum-time 2-vector LP router across 6 depth pairs and 9 toroidal wraps.

    Used by: Strat8B (and decommissioned Strat4B).
    """
    choice = 0
    best_dist = float("inf")
    for layer in (0, 1, 2, 3):
        vx, vy = vectors[layer]
        ddx = dx - vx
        ddy = dy - vy
        d2 = ddx * ddx + ddy * ddy
        if d2 < best_dist:
            best_dist = d2
            choice = layer

    distance = dx * dx + dy * dy
    if inside or distance == 0.0 or (distance < 6400.0 and best_dist < distance):
        return choice

    best_days = float("inf")
    for first, second in PAIRS:
        ax, ay = vectors[first]
        bx, by = vectors[second]
        det = ax * by - ay * bx
        if abs(det) < EPS:
            continue
        inv_det = 1.0 / det
        ax_d = ax * inv_det
        ay_d = ay * inv_det
        bx_d = bx * inv_det
        by_d = by * inv_det
        for wx, wy in WRAPS:
            x = dx + wx
            y = dy + wy
            first_days = x * by_d - y * bx_d
            if first_days < 0.0 or first_days >= best_days:
                continue
            second_days = ax_d * y - ay_d * x
            if second_days >= 0.0:
                total = first_days + second_days
                if total < best_days:
                    best_days = total
                    choice = first if first_days >= second_days else second
    return choice
