"""Prefix memory packer.

Byte 0 is the one-byte shuttle. Each later field is appended, so a jellyfish
with N bytes is a prefix of one with N+1 bytes. A field is present only when
its last bit fits. Absent fields decode as the smaller policy's defaults.
"""

from __future__ import annotations

# (name, width). Widths are bits. Order is the prefix order.
_FIELDS: list[tuple[str, int]] = [
    # Byte 1: shuttle genome.
    ("cruise_feed", 2),
    ("cruise_breed", 2),
    ("brake", 2),
    ("been_inside", 1),
    ("predator_exit", 1),
    # Byte 2: patience and the quadrant that last reached a goal.
    ("patience", 4),
    ("quadrant", 2),
    ("quadrant_known", 1),
    ("mature", 1),
    # Byte 3: summer eat counter.
    ("eat_count", 7),
    ("feed_known", 1),
    # Byte 4: coarse feeding anchor (~62 km).
    ("feed_x", 4),
    ("feed_y", 4),
    # Bytes 5-8: position (~16 km), mode, 45-degree headings.
    ("pos_x", 6),
    ("pos_y", 6),
    ("mode", 3),
    ("init", 1),
    ("head0", 3),
    ("head1", 3),
    ("head2", 3),
    ("head3", 3),
    ("head_known", 4),
    # Bytes 9-12: headings at ~1.4 degrees, so a 30-degree spread stays general.
    ("head8_0", 8),
    ("head8_1", 8),
    ("head8_2", 8),
    ("head8_3", 8),
    # Bytes 13-16: chord, predator center, breeding anchor.
    ("linger", 6),
    ("chord", 6),
    ("chord_known", 1),
    ("chord_goal", 1),
    ("pred_x", 4),
    ("pred_y", 4),
    ("pred_known", 1),
    ("breed_x", 4),
    ("breed_y", 4),
    ("breed_known", 1),
    # Trip length, salt, plan cursor, separate eat totals.
    ("was_feed", 1),
    ("was_breed", 1),
    ("was_pred", 1),
    ("plan_repeats", 1),
    ("trip", 6),
    ("trip_known", 1),
    ("pred_bearing", 3),
    ("pred_bearing_known", 1),
    ("salt", 8),
    ("plan_cursor", 8),
    ("eat_life", 8),
    ("eat_summer", 8),
    ("disagree", 8),
    # Wider coordinates (0.1 km) and headings, then the stored plan.
    ("pos_x16", 16),
    ("pos_y16", 16),
    ("feed_x16", 16),
    ("feed_y16", 16),
    ("breed_x16", 16),
    ("breed_y16", 16),
    ("pred_x16", 16),
    ("pred_y16", 16),
    ("head16_0", 16),
    ("head16_1", 16),
    ("head16_2", 16),
    ("head16_3", 16),
    ("plan0", 8),
    ("plan1", 8),
    ("plan2", 8),
    ("plan3", 8),
    ("border1_x", 16),
    ("border1_y", 16),
    ("border2_x", 16),
    ("border2_y", 16),
    ("border_known", 1),
    ("border_zone", 2),
    ("sample2_x", 16),
    ("sample2_y", 16),
    ("sample2_known", 1),
    ("pos_xf", 32),
    ("pos_yf", 32),
    ("feed_xf", 32),
    ("feed_yf", 32),
    ("breed_xf", 32),
    ("breed_yf", 32),
    ("pred_xf", 32),
    ("pred_yf", 32),
]

for _zone in range(3):
    _FIELDS.extend(
        [
            (f"tab_linger{_zone}", 8),
            (f"tab_entry{_zone}", 8),
            (f"tab_exit{_zone}", 8),
            (f"tab_brake{_zone}", 2),
            (f"tab_known{_zone}", 1),
        ]
    )

FIELDS: tuple[tuple[str, int], ...] = tuple(_FIELDS)

_OFFSETS: dict[str, tuple[int, int]] = {}
_cursor = 0
for _name, _width in FIELDS:
    _OFFSETS[_name] = (_cursor, _width)
    _cursor += _width
TOTAL_BITS = _cursor


def field_present(memory_size: int, name: str) -> bool:
    """True when ``name`` fits in the first ``memory_size`` bytes."""
    start, width = _OFFSETS[name]
    return start + width <= memory_size * 8


def minimum_bytes(name: str) -> int:
    """Smallest memory size that stores ``name``."""
    start, width = _OFFSETS[name]
    return (start + width + 7) // 8


def read_ints(raw: bytearray, memory_size: int | None = None) -> dict[str, int]:
    """Decode every field that fits. Missing names are absent, not defaulted."""
    size = len(raw) if memory_size is None else memory_size
    total = size * 8
    if not raw or total <= 0:
        return {}
    nbytes = min(len(raw), (total + 7) // 8)
    bits = int.from_bytes(raw[:nbytes], "little")
    values: dict[str, int] = {}
    for name, width in FIELDS:
        start, _width = _OFFSETS[name]
        if start + width > total:
            break
        values[name] = (bits >> start) & ((1 << width) - 1)
    return values


def write_ints(raw: bytearray, values: dict[str, int], memory_size: int | None = None) -> None:
    """Write present fields. Bits past the logical size, and unused high bits, stay."""
    size = len(raw) if memory_size is None else memory_size
    total = min(size, len(raw)) * 8
    bits = 0
    used = 0
    for name, width in FIELDS:
        start, _width = _OFFSETS[name]
        if start + width > total:
            break
        mask = (1 << width) - 1
        bits |= (int(values.get(name, 0)) & mask) << start
        used = start + width
    if used <= 0:
        return
    nbytes = (used + 7) // 8
    encoded = bits.to_bytes(nbytes, "little")
    if used % 8:
        keep = (1 << (used % 8)) - 1
        raw[nbytes - 1] = (raw[nbytes - 1] & ~keep) | encoded[nbytes - 1]
        raw[: nbytes - 1] = encoded[: nbytes - 1]
    else:
        raw[:nbytes] = encoded
