"""Bit-packed jellyfish memory, laid out according to how many bytes we have.

Fields are listed from most to least important. A field with width 0 does not
exist in that tier. All positions are measured from the (estimated) centre of
the breeding zone, so that centre never has to be stored.
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from math import floor

from core.constants import OCEAN_SIZE

Point = tuple[float, float]


@dataclass(frozen=True)
class Layout:
    pos: int  # bits per position coordinate
    head: int  # bits per current heading
    feed: int  # bits per feeding-centre coordinate
    pred: int  # bits per predator-centre coordinate
    genes: int  # bits of heritable behaviour

    @property
    def bits(self) -> int:
        flags = 3  # yesterday's zone sensors
        total = 2 * self.pos + 4 * self.head + 2 * self.feed + 1 + flags
        if self.pred:
            total += 2 * self.pred + 1
        return total + self.genes


MIN_NAVIGATION_BYTES = 6

# (minimum bytes, layout), largest first
TIERS = (
    (22, Layout(pos=16, head=16, feed=16, pred=16, genes=6)),
    (16, Layout(pos=16, head=8, feed=8, pred=8, genes=6)),
    (10, Layout(pos=11, head=6, feed=7, pred=6, genes=3)),
    (8, Layout(pos=9, head=5, feed=6, pred=4, genes=1)),
    (7, Layout(pos=8, head=4, feed=6, pred=3, genes=0)),
    (6, Layout(pos=7, head=3, feed=5, pred=3, genes=0)),
)


def layout_for(memory_size: int) -> Layout | None:
    """The richest layout that fits, or None if we cannot track position."""
    for minimum, layout in TIERS:
        if memory_size >= minimum:
            return layout
    return None


@dataclass
class State:
    pos: Point = (0.0, 0.0)
    headings: tuple[float | None, ...] = (None, None, None, None)
    # While feed_known is False, `feed` holds the exploration waypoint instead.
    feed: Point = (0.0, 0.0)
    feed_known: bool = False
    pred: Point | None = None
    was_feed: bool = False
    was_breed: bool = False
    was_pred: bool = False
    genes: int = 0
    extra: object = None  # extras.Extra, large memories only


class _Bits:
    def __init__(self, value: int = 0) -> None:
        self.value = value
        self.offset = 0

    def read(self, width: int) -> int:
        out = (self.value >> self.offset) & ((1 << width) - 1)
        self.offset += width
        return out

    def write(self, width: int, field: int) -> None:
        self.value |= (field & ((1 << width) - 1)) << self.offset
        self.offset += width


def _encode_coordinate(v: float, width: int, rng: random.Random) -> int:
    """Stochastic rounding: unbiased, so errors do not pile up in one direction.

    A value that is already on the grid is stored exactly.
    """
    scaled = (v % OCEAN_SIZE) / OCEAN_SIZE * (1 << width)
    nearest = round(scaled)
    if abs(scaled - nearest) < 1e-6:
        return nearest % (1 << width)
    return floor(scaled + rng.random()) % (1 << width)


def _decode_coordinate(raw: int, width: int) -> float:
    return raw * OCEAN_SIZE / (1 << width)


def load(memory: bytearray, layout: Layout) -> State:
    bits = _Bits(int.from_bytes(memory[: (layout.bits + 7) // 8], "little"))

    def point(width: int) -> Point:
        x = _decode_coordinate(bits.read(width), width)
        y = _decode_coordinate(bits.read(width), width)
        return x, y

    state = State()
    state.pos = point(layout.pos)
    levels = (1 << layout.head) - 1
    headings = []
    for _ in range(4):
        raw = bits.read(layout.head)  # 0 means "not seen yet"
        headings.append(None if raw == 0 else (raw - 1) * 360 / levels)
    state.headings = tuple(headings)
    state.feed = point(layout.feed)
    state.feed_known = bool(bits.read(1))
    state.was_feed = bool(bits.read(1))
    state.was_breed = bool(bits.read(1))
    state.was_pred = bool(bits.read(1))
    if layout.pred:
        pred = point(layout.pred)
        if bits.read(1):
            state.pred = pred
    state.genes = bits.read(layout.genes)
    return state


def save(memory: bytearray, layout: Layout, state: State, rng: random.Random):
    bits = _Bits()

    def point(p: Point, width: int) -> None:
        bits.write(width, _encode_coordinate(p[0], width, rng))
        bits.write(width, _encode_coordinate(p[1], width, rng))

    point(state.pos, layout.pos)
    levels = (1 << layout.head) - 1
    for h in state.headings:
        raw = 0 if h is None else 1 + round(h / 360 * levels) % levels
        bits.write(layout.head, raw)
    point(state.feed, layout.feed)
    bits.write(1, state.feed_known)
    bits.write(1, state.was_feed)
    bits.write(1, state.was_breed)
    bits.write(1, state.was_pred)
    if layout.pred:
        point(state.pred or (0.0, 0.0), layout.pred)
        bits.write(1, state.pred is not None)
    bits.write(layout.genes, state.genes)
    size = (layout.bits + 7) // 8
    memory[:size] = bits.value.to_bytes(size, "little")
