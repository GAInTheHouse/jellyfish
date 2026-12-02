"""Group 9's 664-byte mapped policy layout, including three candidate bitmaps."""

import struct

from players.group9.mapping import MAP_BYTES

FieldOffsets = dict[str, tuple[int, int]]

FLAGS = "metadata"
POS_X, POS_Y = "pos_x", "pos_y"
CURRENT_KEYS = ("surface", "shallow", "medium", "deep")
ZONE_FLAGS = "zone_flags"
CENTER_BREED_X, CENTER_BREED_Y = "breed_x", "breed_y"
CENTER_FEED_X, CENTER_FEED_Y = "feed_x", "feed_y"
CENTER_PRED_X, CENTER_PRED_Y = "predator_x", "predator_y"
ROUTE_MEMORY = "plan_and_maps"
FIELDS = (
    (FLAGS, 1),
    (POS_X, 8),
    (POS_Y, 8),
    *((name, 4) for name in CURRENT_KEYS),
    (ZONE_FLAGS, 1),
    (CENTER_BREED_X, 4),
    (CENTER_BREED_Y, 4),
    (CENTER_FEED_X, 4),
    (CENTER_FEED_Y, 4),
    (CENTER_PRED_X, 4),
    (CENTER_PRED_Y, 4),
)
HEADER_BYTES = sum(width for _, width in FIELDS)
PLAN_BYTES = 6
SEARCH_PHASE_SLOT = 5
REQUIRED_MEMORY = HEADER_BYTES + PLAN_BYTES + 3 * MAP_BYTES
FOOD_SEEN = 32
BREEDING_SEEN = 64
MAPS_INITIALIZED = 128
PREDATOR_SEEN = 32  # separate zone-flags byte


def memory_offsets(memory: bytearray) -> FieldOffsets:
    """Field offsets and widths; every named coordinate has distinct storage."""
    if len(memory) < HEADER_BYTES:
        return {}
    fields, offset = {}, 0
    for name, width in FIELDS:
        fields[name] = (offset, width)
        offset += width
    fields[ROUTE_MEMORY] = (offset, len(memory) - offset)
    return fields


def read_float(memory: bytearray, offset: int, width: int) -> float:
    return struct.unpack_from("<d" if width == 8 else "<f", memory, offset)[0]


def write_float(value: float, memory: bytearray, offset: int, width: int) -> None:
    struct.pack_into("<d" if width == 8 else "<f", memory, offset, value)


def clear_route(memory: bytearray, plan_offset: int, goal: int = 0) -> None:
    # Preserve the search phase in the final byte.
    memory[plan_offset : plan_offset + SEARCH_PHASE_SLOT] = bytes([goal, 0, 0, 0, 0])
