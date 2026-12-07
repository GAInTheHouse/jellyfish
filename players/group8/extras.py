"""New kinds of memory for large budgets, stored after the navigation state.

Features are added in order of priority as long as they fit:

| Feature   | What it remembers                                         |
| :-------- | :-------------------------------------------------------- |
| crossings | Where we entered or left each zone, to solve for centres  |
| visited   | Which parts of the ocean have been searched               |
| trip      | How many days each trip between the zones really took     |
| spot      | Where our longest unbroken stay in the feeding zone began |
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field, replace
from math import hypot

from core.constants import OCEAN_SIZE, ZONE_RADIUS
from core.geometry import wrap
from core.snapshot import JellyfishSnapshot
from players.group8 import zones
from players.group8.memory import State, _Bits, _decode_coordinate, _encode_coordinate
from players.group8.navigation import delta

OFFSET = 22  # bytes used by the most precise navigation layout
POINT_BITS = 16
BREED, FEED, PRED = range(3)
FIT_STEPS = 15
FIT_TOLERANCE = 60.0  # km: a fit that leaves larger errors is not trusted
TRIP_LIMIT = 90  # days: longest remembered trip that affects departure
GOOD_STAY = 10  # days before a remembered spot is worth aiming for
MIN_FROM_BREED = 2 * ZONE_RADIUS
WAYPOINT_REACHED = 120.0
NEAREST_CHOICES = 4
UPGRADES = (
    ("crossings", 2),
    ("crossings", 4),
    ("visited", 10),
    ("trip", 1),
    ("spot", 1),
    ("crossings", 8),
    ("visited", 20),
)
# switched off: these two slowed growth when the feeding zone was half covered
DISABLED: set[str] = {"visited", "spot"}

Point = tuple[float, float]


@dataclass(frozen=True)
class Features:
    crossings: int = 0  # edge points kept per zone
    visited: int = 0  # cells per side of the searched-area grid
    trip: int = 0
    spot: int = 0

    @property
    def bits(self) -> int:
        total = 3 * (self.crossings * 2 * POINT_BITS + 7) if self.crossings else 0
        total += self.visited**2
        total += 29 * self.trip
        total += (14 + 4 * POINT_BITS) * self.spot
        return total


def features_for(memory_size: int) -> Features:
    """The most useful set of features that fits after the navigation state."""
    chosen = Features()
    for name, value in UPGRADES:
        if name in DISABLED:
            continue
        upgraded = replace(chosen, **{name: value})
        if OFFSET * 8 + upgraded.bits > memory_size * 8:
            break
        chosen = upgraded
    return chosen


@dataclass
class Extra:
    features: Features
    points: list[list[Point]] = field(default_factory=lambda: [[], [], []])
    oldest: list[int] = field(default_factory=lambda: [0, 0, 0])
    visited: int = 0
    trip_goal: int = 0  # 0 none, 1 breeding, 2 feeding
    timer: int = 0
    days_to: list[int] = field(default_factory=lambda: [0, 0])  # breeding, feeding
    streak: int = 0
    best: int = 0
    start: Point = (0.0, 0.0)
    spot: Point = (0.0, 0.0)


def _read_point(bits: _Bits) -> Point:
    x = _decode_coordinate(bits.read(POINT_BITS), POINT_BITS)
    return x, _decode_coordinate(bits.read(POINT_BITS), POINT_BITS)


def _write_point(bits: _Bits, point: Point, rng: random.Random) -> None:
    for value in point:
        bits.write(POINT_BITS, _encode_coordinate(value, POINT_BITS, rng))


def load(memory: bytearray, features: Features) -> Extra:
    extra = Extra(features)
    size = (features.bits + 7) // 8
    bits = _Bits(int.from_bytes(memory[OFFSET : OFFSET + size], "little"))
    if features.crossings:
        for zone in (BREED, FEED, PRED):
            count, extra.oldest[zone] = bits.read(4), bits.read(3)
            stored = [_read_point(bits) for _ in range(features.crossings)]
            extra.points[zone] = stored[:count]
    extra.visited = bits.read(features.visited**2)
    if features.trip:
        extra.trip_goal, extra.timer = bits.read(2), bits.read(9)
        extra.days_to = [bits.read(9), bits.read(9)]
    if features.spot:
        extra.streak, extra.best = bits.read(7), bits.read(7)
        extra.start, extra.spot = _read_point(bits), _read_point(bits)
    return extra


def save(memory: bytearray, extra: Extra, rng: random.Random) -> None:
    features = extra.features
    bits = _Bits()
    if features.crossings:
        for zone in (BREED, FEED, PRED):
            stored = extra.points[zone]
            bits.write(4, len(stored))
            bits.write(3, extra.oldest[zone])
            for i in range(features.crossings):
                _write_point(bits, stored[i] if i < len(stored) else (0.0, 0.0), rng)
    bits.write(features.visited**2, extra.visited)
    if features.trip:
        bits.write(2, extra.trip_goal)
        bits.write(9, extra.timer)
        for days in extra.days_to:
            bits.write(9, days)
    if features.spot:
        bits.write(7, extra.streak)
        bits.write(7, extra.best)
        _write_point(bits, extra.start, rng)
        _write_point(bits, extra.spot, rng)
    size = (features.bits + 7) // 8
    memory[OFFSET : OFFSET + size] = bits.value.to_bytes(size, "little")


def forget_journey(extra: Extra) -> None:
    """A newborn inherits what its parent knew, but not a trip in progress."""
    extra.trip_goal = extra.timer = extra.streak = 0


# ------------------------------------------------------------------ crossings
def fit_center(center: Point, points: list[Point]) -> Point | None:
    """Centre of a zone-sized circle through the edge points, searched from
    `center`. None if no nearby circle explains them well."""
    cx, cy = center
    for _ in range(FIT_STEPS):
        step_x = step_y = 0.0
        for p in points:
            dx, dy = delta(p, (cx, cy))
            length = hypot(dx, dy) or 1.0
            target = p[0] + dx / length * ZONE_RADIUS, p[1] + dy / length * ZONE_RADIUS
            move = delta((cx, cy), target)
            step_x += move[0]
            step_y += move[1]
        cx += step_x / len(points)
        cy += step_y / len(points)
    worst = max(abs(hypot(*delta((cx, cy), p)) - ZONE_RADIUS) for p in points)
    return (wrap(cx), wrap(cy)) if worst <= FIT_TOLERANCE else None


def _remember(extra: Extra, zone: int, point: Point) -> None:
    stored = extra.points[zone]
    if len(stored) < extra.features.crossings:
        stored.append(point)
    else:
        stored[extra.oldest[zone]] = point
        extra.oldest[zone] = (extra.oldest[zone] + 1) % extra.features.crossings


def shift(extra: Extra, offset: Point) -> None:
    """The origin moved by `offset`: re-express every stored position."""

    def moved(p: Point) -> Point:
        return wrap(p[0] - offset[0]), wrap(p[1] - offset[1])

    extra.points = [[moved(p) for p in stored] for stored in extra.points]
    extra.start, extra.spot = moved(extra.start), moved(extra.spot)


def _use_crossings(s: JellyfishSnapshot, state: State, extra: Extra, was) -> None:
    inside = (s.in_breeding_zone, s.in_feeding_zone, s.in_predator_zone)
    for zone in (BREED, FEED, PRED):
        if inside[zone] == was[zone]:
            continue
        # the edge lies somewhere on yesterday's step: take the middle
        point = (
            wrap(state.pos[0] - s.velocity[0] / 2),
            wrap(state.pos[1] - s.velocity[1] / 2),
        )
        _remember(extra, zone, point)
        center = ((0.0, 0.0), state.feed, state.pred)[zone]
        if len(extra.points[zone]) < 2 or center is None:
            continue
        fitted = fit_center(center, extra.points[zone])
        if fitted is None:
            continue
        # never accept an estimate that contradicts today's sensor
        fitted = zones.refine(fitted, state.pos, (0.0, 0.0), inside[zone], inside[zone])
        if zone == FEED:
            state.feed = fitted
        elif zone == PRED:
            state.pred = fitted
        else:
            offset = delta((0.0, 0.0), fitted)
            state.pos = wrap(state.pos[0] - offset[0]), wrap(state.pos[1] - offset[1])
            state.feed = (
                wrap(state.feed[0] - offset[0]),
                wrap(state.feed[1] - offset[1]),
            )
            if state.pred is not None:
                state.pred = (
                    wrap(state.pred[0] - offset[0]),
                    wrap(state.pred[1] - offset[1]),
                )
            shift(extra, offset)


# ------------------------------------------------------------ the other three
def _cell(point: Point, side: int) -> int:
    width = OCEAN_SIZE / side
    column = int(point[0] % OCEAN_SIZE / width) % side
    row = int(point[1] % OCEAN_SIZE / width) % side
    return row * side + column


def is_visited(extra: Extra, point: Point) -> bool:
    return bool(extra.visited >> _cell(point, extra.features.visited) & 1)


def next_waypoint(extra: Extra, pos: Point, rng: random.Random) -> Point | None:
    """One of the nearest places not yet searched that could hold food."""
    side = extra.features.visited
    width = OCEAN_SIZE / side
    options = []
    for cell in range(side * side):
        if extra.visited >> cell & 1:
            continue
        row, column = divmod(cell, side)
        center = (column + 0.5) * width, (row + 0.5) * width
        if hypot(*delta((0.0, 0.0), center)) < MIN_FROM_BREED:
            continue
        away = hypot(*delta(pos, center))
        if away >= WAYPOINT_REACHED:
            options.append((away, center))
    if not options:
        extra.visited = 0  # searched everywhere: start again
        return None
    options.sort()
    return rng.choice(options[:NEAREST_CHOICES])[1]


def _time_trip(s: JellyfishSnapshot, extra: Extra, was, to_breed: bool) -> None:
    goal = 1 if to_breed else 2
    arrived = s.in_breeding_zone if to_breed else s.in_feeding_zone
    left_other = (
        was[FEED] and not s.in_feeding_zone
        if to_breed
        else was[BREED] and not s.in_breeding_zone
    )
    if arrived:
        if extra.trip_goal == goal:
            extra.days_to[goal - 1] = extra.timer
        extra.trip_goal = extra.timer = 0
    elif left_other:
        extra.trip_goal, extra.timer = goal, 1
    elif extra.trip_goal == goal:
        extra.timer = min(511, extra.timer + 1)
    else:
        extra.trip_goal = extra.timer = 0


def trip_days(extra: Extra | None, to_breed: bool) -> int:
    """Days the last such trip took, or 0 if unknown."""
    if extra is None or not extra.features.trip:
        return 0
    return min(TRIP_LIMIT, extra.days_to[0 if to_breed else 1])


def _track_stay(s: JellyfishSnapshot, state: State, extra: Extra) -> None:
    if not s.in_feeding_zone or s.in_predator_zone:
        extra.streak = 0
        return
    if extra.streak == 0:
        extra.start = state.pos
    extra.streak = min(127, extra.streak + 1)
    if extra.streak > extra.best:
        extra.best, extra.spot = extra.streak, extra.start


def good_spot(extra: Extra | None, center: Point) -> Point | None:
    if extra is None or not extra.features.spot or extra.best < GOOD_STAY:
        return None
    if hypot(*delta(center, extra.spot)) > ZONE_RADIUS:
        return None  # the estimate has moved: the spot no longer fits
    return extra.spot


def observe(s: JellyfishSnapshot, state: State, extra: Extra, first_turn: bool) -> None:
    """Update the features from today's senses. `state` still holds yesterday's
    zone flags."""
    was = (state.was_breed, state.was_feed, state.was_pred)
    if not first_turn and extra.features.crossings:
        _use_crossings(s, state, extra, was)
    if extra.features.visited:
        extra.visited |= 1 << _cell(state.pos, extra.features.visited)
    if not first_turn and extra.features.trip:
        breeding_season = s.season.name in ("FALL", "WINTER")
        _time_trip(s, extra, was, breeding_season and s.reproduction_capacity > 0)
    if extra.features.spot:
        _track_stay(s, state, extra)
