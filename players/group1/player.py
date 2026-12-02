from itertools import combinations, product
from math import floor

from core.action import Action
from core.constants import EPS, OCEAN_SIZE
from core.current import Current
from core.depth import Depth
from core.player import Player
from core.seasons import Season
from core.snapshot import JellyfishSnapshot

_GRID_SIZE = 256  # 1-byte toroidal grid (256x256 cells, ~3.9 km/cell)
_HALF_GRID = _GRID_SIZE // 2
_CELL_KM = OCEAN_SIZE / _GRID_SIZE
_INV_CELL_KM = _GRID_SIZE / OCEAN_SIZE
_FLAG = 128  # high bit (bit 7) used for boolean flags in memory[0..1]
_HEADING_MASK = _FLAG - 1  # low 7 bits (1..127 = heading bin, 0 = unknown)
_ONE_WAY_GAP = 118  # ~335 deg empty arc => all 4 currents lie within ~25 deg cone
_ACTIONS = tuple(Action(depth) for depth in Depth)  # indexed 0..3 (Surface..Deep)
_PAIRS = tuple(combinations(range(4), 2))
_WRAPS = tuple(product((0.0, -OCEAN_SIZE, OCEAN_SIZE), repeat=2))
# Precomputed (vx, vy) lookup per depth: index 0 = unknown (0, 0), 1..127 = heading bins
_VELOCITIES = tuple(
    ((0.0, 0.0),)
    + tuple(
        Current(depth, bin_index * 360 / _HEADING_MASK).velocity
        for bin_index in range(_HEADING_MASK)
    )
    for depth in Depth
)
_VEL0, _VEL1, _VEL2, _VEL3 = _VELOCITIES
_DEEP_SPEED = Depth.DEEP.speed


def _displacement(target: int, position: int) -> float:
    """Compute shortest signed toroidal displacement along one axis.

    Args:
        target: Target coordinate on the 256-cell grid (0..255).
        position: Current coordinate on the 256-cell grid (0..255).

    Returns:
        Signed displacement from `position` to `target` in km, in [-500, 500).
    """
    return ((target - position + _HALF_GRID) % _GRID_SIZE - _HALF_GRID) * _CELL_KM


def _is_one_way(h0: int, h1: int, h2: int, h3: int) -> bool:
    """Check whether all four learned currents lie inside a narrow cone.

    Args:
        h0: Surface heading bin (1..127).
        h1: Shallow heading bin (1..127).
        h2: Medium heading bin (1..127).
        h3: Deep heading bin (1..127).

    Returns:
        True if the largest empty circular arc is at least `_ONE_WAY_GAP`
        (~335 degrees), meaning the currents are too collinear for 2D steering.
    """
    o0, o1, o2, o3 = sorted((h0, h1, h2, h3))
    max_gap = max(o1 - o0, o2 - o1, o3 - o2, _HEADING_MASK - (o3 - o0))
    return max_gap >= _ONE_WAY_GAP


def _route(
    vectors: tuple[tuple[float, float], ...], dx: float, dy: float, inside: bool
) -> int:
    """Choose the depth layer to reach or hold a target displacement on the torus.

    Uses 1-step greedy distance when already inside the target zone or within
    80 km; otherwise solves the minimum-time 2-vector LP across all 6 depth
    pairs and 9 toroidal wraps via Cramer's rule.

    Args:
        vectors: 4-tuple of `(vx, vy)` daily drift vectors (km/day) for depths 0..3.
        dx: Signed x displacement to target in km (east positive).
        dy: Signed y displacement to target in km (south positive).
        inside: True if the jellyfish is already inside its target zone.

    Returns:
        Integer depth index (0=SURFACE, 1=SHALLOW, 2=MEDIUM, 3=DEEP).
    """
    # 1-step greedy choice: depth that lands closest to the target after one day.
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

    # Stay on 1-step greedy when already inside the target zone or within 80 km.
    distance = dx * dx + dy * dy
    if inside or distance == 0.0 or (distance < 6400.0 and best_dist < distance):
        return choice

    # 2-vector LP: solve t1*a + t2*b = (dx+wx, dy+wy) via Cramer's rule over 6 pairs x 9 wraps.
    best_days = float("inf")
    for first, second in _PAIRS:
        ax, ay = vectors[first]
        bx, by = vectors[second]
        det = ax * by - ay * bx
        if abs(det) < EPS:
            continue  # parallel currents cannot span 2D
        inv_det = 1.0 / det
        ax_d = ax * inv_det
        ay_d = ay * inv_det
        bx_d = bx * inv_det
        by_d = by * inv_det
        for wx, wy in _WRAPS:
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
                    # Ride whichever leg of the optimal pair has more days remaining
                    choice = first if first_days >= second_days else second
    return choice


def _seasonal(snapshot: JellyfishSnapshot) -> Action:
    """Zero-memory seasonal pacing used for `memory_size < 8` or collinear currents.

    Args:
        snapshot: Current day's sensory snapshot for one jellyfish.

    Returns:
        Action selecting SURFACE in predators or active-season search, else DEEP.
    """
    if snapshot.in_predator_zone:
        return _ACTIONS[0]
    if snapshot.season == Season.SUMMER and not snapshot.in_feeding_zone:
        return _ACTIONS[0]
    if (
        snapshot.season == Season.WINTER
        and snapshot.reproduction_capacity
        and not snapshot.in_breeding_zone
    ):
        return _ACTIONS[0]
    return _ACTIONS[3]


class Player1(Player):
    """Group 1 waypoint-navigating jellyfish player (uses 8 bytes of memory).

    8-byte memory layout (inherited by offspring):
        memory[0]: bit 7 = was_in_predator, bits 6..0 = Surface heading bin (0=unknown, 1..127)
        memory[1]: bit 7 = has_food,        bits 6..0 = Shallow heading bin
        memory[2]: bit 7 = unused,          bits 6..0 = Medium heading bin
        memory[3]: bit 7 = unused,          bits 6..0 = Deep heading bin
        memory[4]: current x on 256-cell torus (origin 0 = breeding spawn)
        memory[5]: current y on 256-cell torus (origin 0 = breeding spawn)
        memory[6]: memorized feeding zone x on 256-cell torus
        memory[7]: memorized feeding zone y on 256-cell torus
    """

    def _advance(self, position: int, velocity: float) -> int:
        """Advance a 1-byte grid coordinate using unbiased stochastic rounding.

        Args:
            position: Current integer cell coordinate (0..255).
            velocity: Daily displacement along this axis in km/day.

        Returns:
            Updated wrapped integer cell coordinate (0..255).
        """
        exact = position + velocity * _INV_CELL_KM
        lower = floor(exact)
        return (lower + (self.rng.random() < exact - lower)) % _GRID_SIZE

    def act(self, snapshot: JellyfishSnapshot) -> Action:
        """Update jellyfish memory and choose today's depth action.

        Args:
            snapshot: Start-of-day sensory snapshot for one living jellyfish;
                `snapshot.memory` is mutated in place.

        Returns:
            Action specifying which depth current to ride today.
        """
        if self.memory_size < 8:
            return _seasonal(snapshot)

        memory = snapshot.memory
        m0 = memory[0]
        m1 = memory[1]
        was_in_predator = bool(m0 & _FLAG)
        has_food = bool(m1 & _FLAG)
        h0 = m0 & _HEADING_MASK  # Surface heading bin (0 = unknown)
        h1 = m1 & _HEADING_MASK  # Shallow heading bin
        h2 = memory[2] & _HEADING_MASK  # Medium heading bin
        h3 = memory[3] & _HEADING_MASK  # Deep heading bin

        # Record the current depth's heading bin if we haven't learned it yet.
        depth = int(snapshot.depth)
        if depth == 0 and not h0:
            h0 = round(snapshot.heading * _HEADING_MASK / 360) % _HEADING_MASK + 1
            memory[0] = (m0 & _FLAG) | h0
        elif depth == 1 and not h1:
            h1 = round(snapshot.heading * _HEADING_MASK / 360) % _HEADING_MASK + 1
            memory[1] = (m1 & _FLAG) | h1
        elif depth == 2 and not h2:
            h2 = round(snapshot.heading * _HEADING_MASK / 360) % _HEADING_MASK + 1
            memory[2] = (memory[2] & _FLAG) | h2
        elif depth == 3 and not h3:
            h3 = round(snapshot.heading * _HEADING_MASK / 360) % _HEADING_MASK + 1
            memory[3] = (memory[3] & _FLAG) | h3

        vectors = (_VEL0[h0], _VEL1[h1], _VEL2[h2], _VEL3[h3])

        # Dead-reckon yesterday's drift (skip newborns' first turn: they don't drift on birth day).
        x = memory[4]
        y = memory[5]
        vx, vy = snapshot.velocity
        age = snapshot.age_days
        if age > 1 or (age == 1 and snapshot.birth_day_of_year == 1):
            x = self._advance(x, vx)
            y = self._advance(y, vy)
            memory[4] = x
            memory[5] = y

        # Predator escape: on entry pick fastest opposing current (else SURFACE) and hold until out.
        in_pred = snapshot.in_predator_zone
        memory[0] = h0 | (_FLAG if in_pred else 0)
        if in_pred:
            if was_in_predator:
                return _ACTIONS[depth]

            escape = 0
            best_proj = float("inf")
            for layer in (0, 1, 2, 3):
                cx, cy = vectors[layer]
                proj = cx * vx + cy * vy
                if proj < best_proj:
                    best_proj = proj
                    escape = layer
            if best_proj < -_DEEP_SPEED * snapshot.speed:
                return _ACTIONS[escape]
            return _ACTIONS[0]

        # Save feeding coordinates on first entry (inherited by offspring).
        if snapshot.in_feeding_zone and not has_food:
            memory[6] = x
            memory[7] = y
            memory[1] = h1 | _FLAG
            has_food = True

        # Take 1 extra buffer step away from the predator boundary on the day we exit.
        if was_in_predator:
            return _ACTIONS[depth]

        # Visit any unlearned depth first (takes 3 days once per lineage).
        if not h0:
            return _ACTIONS[0]
        if not h1:
            return _ACTIONS[1]
        if not h2:
            return _ACTIONS[2]
        if not h3:
            return _ACTIONS[3]

        # Narrow-cone / collinear oceans: fall back to seasonal speed pacing.
        if _is_one_way(h0, h1, h2, h3):
            return _seasonal(snapshot)

        # Head back to breeding in late Fall/Winter if carrying capacity; else target feeding.
        breeding = snapshot.reproduction_capacity > 0 and snapshot.day_of_year >= 215
        if not breeding and not has_food:
            # Explore 2D by mixing SURFACE with the depth most perpendicular to SURFACE.
            sx, sy = vectors[0]
            cross = 1
            best_cross = -1.0
            for layer in (1, 2, 3):
                lx, ly = vectors[layer]
                area = abs(sx * ly - sy * lx)
                if area > best_cross:
                    best_cross = area
                    cross = layer
            return _ACTIONS[cross if self.rng.random() < 0.65 else 0]

        target_x, target_y = (0, 0) if breeding else (memory[6], memory[7])
        inside = snapshot.in_breeding_zone if breeding else snapshot.in_feeding_zone
        choice = _route(
            vectors, _displacement(target_x, x), _displacement(target_y, y), inside
        )
        return _ACTIONS[choice]
