from itertools import combinations, product
from math import floor

from core.action import Action
from core.constants import EPS, OCEAN_SIZE
from core.current import Current
from core.depth import Depth
from core.player import Player
from core.seasons import Season
from core.snapshot import JellyfishSnapshot

_GRID_SIZE = 256
_CELL_KM = OCEAN_SIZE / _GRID_SIZE
_FLAG = 128
_HEADING_MASK = _FLAG - 1
_ACTIONS = tuple(Action(depth) for depth in Depth)
_PAIRS = tuple(combinations(Depth, 2))
_WRAPS = tuple(product((0.0, -OCEAN_SIZE, OCEAN_SIZE), repeat=2))
_VELOCITIES = tuple(
    ((0.0, 0.0),)
    + tuple(
        Current(depth, bin_index * 360 / _HEADING_MASK).velocity
        for bin_index in range(_HEADING_MASK)
    )
    for depth in Depth
)


def _displacement(target, position):
    half = _GRID_SIZE // 2
    return ((target - position + half) % _GRID_SIZE - half) * _CELL_KM


def _route(vectors, dx, dy, inside):
    def distance_after(depth):
        vx, vy = vectors[depth]
        return (dx - vx) ** 2 + (dy - vy) ** 2

    choice = min(Depth, key=distance_after)
    distance = dx * dx + dy * dy
    if (
        inside
        or distance == 0
        or (distance < 80**2 and distance_after(choice) < distance)
    ):
        return choice

    best_days = float("inf")
    for first, second in _PAIRS:
        ax, ay = vectors[first]
        bx, by = vectors[second]
        det = ax * by - ay * bx
        if abs(det) < EPS:
            continue
        for wx, wy in _WRAPS:
            x, y = dx + wx, dy + wy
            first_days = (x * by - y * bx) / det
            second_days = (ax * y - ay * x) / det
            if (
                first_days >= 0
                and second_days >= 0
                and first_days + second_days < best_days
            ):
                best_days = first_days + second_days
                choice = first if first_days >= second_days else second
    return choice


def _seasonal(snapshot):
    if snapshot.in_predator_zone:
        return _ACTIONS[Depth.SURFACE]
    if snapshot.season == Season.SUMMER and not snapshot.in_feeding_zone:
        return _ACTIONS[Depth.SURFACE]
    if (
        snapshot.season == Season.WINTER
        and snapshot.reproduction_capacity
        and not snapshot.in_breeding_zone
    ):
        return _ACTIONS[Depth.SURFACE]
    return _ACTIONS[Depth.DEEP]


class Player1(Player):
    def _advance(self, position, velocity):
        exact = position + velocity / _CELL_KM
        lower = floor(exact)
        return (lower + (self.rng.random() < exact - lower)) % _GRID_SIZE

    def act(self, snapshot: JellyfishSnapshot) -> Action:
        if self.memory_size < 8:
            return _seasonal(snapshot)

        memory = snapshot.memory
        was_in_predator = bool(memory[0] & _FLAG)
        has_food = bool(memory[1] & _FLAG)
        headings = [value & _HEADING_MASK for value in memory[:4]]
        depth = snapshot.depth
        if not headings[depth]:
            heading = round(snapshot.heading * _HEADING_MASK / 360) % _HEADING_MASK + 1
            headings[depth] = heading
            memory[depth] = (memory[depth] & _FLAG) | heading
        vectors = tuple(_VELOCITIES[layer][headings[layer]] for layer in Depth)

        x, y = memory[4:6]
        vx, vy = snapshot.velocity
        age = snapshot.age_days
        if age > 1 or (age == 1 and snapshot.birth_day_of_year == 1):
            x, y = self._advance(x, vx), self._advance(y, vy)
            memory[4:6] = bytes((x, y))

        memory[0] = headings[0] | (_FLAG if snapshot.in_predator_zone else 0)
        if snapshot.in_predator_zone:
            if was_in_predator:
                return _ACTIONS[depth]

            def projection(layer):
                cx, cy = vectors[layer]
                return cx * vx + cy * vy

            escape = min(Depth, key=projection)
            if projection(escape) < -Depth.DEEP.speed * snapshot.speed:
                return _ACTIONS[escape]
            return _ACTIONS[Depth.SURFACE]

        if snapshot.in_feeding_zone and not has_food:
            memory[6:8] = bytes((x, y))
            memory[1] |= _FLAG
            has_food = True
        if was_in_predator:
            return _ACTIONS[depth]
        if 0 in headings:
            return _ACTIONS[headings.index(0)]

        breeding = snapshot.reproduction_capacity > 0 and snapshot.day_of_year >= 215
        if not breeding and not has_food:
            sx, sy = vectors[Depth.SURFACE]
            cross = max(
                (Depth.SHALLOW, Depth.MEDIUM, Depth.DEEP),
                key=lambda layer: abs(sx * vectors[layer][1] - sy * vectors[layer][0]),
            )
            return _ACTIONS[cross if self.rng.random() < 0.65 else Depth.SURFACE]

        target_x, target_y = (0, 0) if breeding else memory[6:8]
        inside = snapshot.in_breeding_zone if breeding else snapshot.in_feeding_zone
        choice = _route(
            vectors, _displacement(target_x, x), _displacement(target_y, y), inside
        )
        return _ACTIONS[choice]
