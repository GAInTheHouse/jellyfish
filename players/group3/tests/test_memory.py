"""Tests for the memory interface (dataclass <-> raw bytes)."""

import pytest

from players.group3.memory import (
    JellyfishMemory,
    Mode,
    ZoneIndex,
    read_memory,
    required_memory_bytes,
    write_memory,
)

MEMORY_SIZE = 1024


def test_layout_fits_in_maximum_memory():
    assert required_memory_bytes(MEMORY_SIZE) <= MEMORY_SIZE


def test_zeroed_memory_reads_as_uninitialized():
    state = read_memory(bytearray(MEMORY_SIZE))
    assert not state.is_initialized
    assert state.mode == Mode.DISCOVER_CURRENTS
    assert not any(state.current_heading_known)
    assert not any(zone.center_known for zone in state.zones)


def test_round_trip_preserves_every_field():
    state = JellyfishMemory(
        is_initialized=True,
        mode=Mode.TRAVEL_TO_FEEDING,
        position=(-123.5, 456.25),
        current_heading_known=[True, False, True, True],
        current_heading_steps=[1, 65535, 32768, 12345],
        feeding_entry_point_known=True,
        feeding_entry_point=(10.0, -20.0),
        plan_days_per_depth=[25, 0, 17, 300],
        current_day_in_plan=41,
        plan_repeats=True,
        travel_retry_count=2,
        lifetime_eat_days=95,
        summer_feed_days=60,
    )
    breeding = state.zones[ZoneIndex.BREEDING]
    breeding.was_inside_yesterday = True
    breeding.center_known = True
    breeding.center = (-499.5, 499.5)
    breeding.interior_points = [(0.0, 0.0), (40.5, -12.25)]
    predator = state.zones[ZoneIndex.PREDATOR]
    predator.border_crossing_known = True
    predator.border_crossing_is_entry = True
    predator.border_crossing_point = (1.5, 2.5)
    predator.border_crossing_velocity = (-40.0, 0.25)

    raw_memory = bytearray(MEMORY_SIZE)
    write_memory(raw_memory, state)
    assert len(raw_memory) == MEMORY_SIZE
    assert read_memory(raw_memory) == state


def test_position_survives_float32_storage():
    state = JellyfishMemory(is_initialized=True, position=(123.456789, -0.000123))
    raw_memory = bytearray(MEMORY_SIZE)
    write_memory(raw_memory, state)
    assert read_memory(raw_memory).position == pytest.approx(state.position, abs=1e-4)


def _populated_state() -> JellyfishMemory:
    """Values that land on every packed grid (0.1 km, 0.25 km, and heading steps)."""
    state = JellyfishMemory(
        is_initialized=True,
        mode=Mode.AT_FEEDING,
        position=(10.0, -20.0),
        current_heading_known=[True, True, True, True],
        # Multiples of 65536/64 so 6-bit, 8-bit, and 16-bit headings agree.
        current_heading_steps=[0, 16384, 32768, 49152],
        feeding_entry_point_known=True,
        feeding_entry_point=(1.0, 2.0),
        plan_days_per_depth=[25, 0, 10, 1],
        current_day_in_plan=3,
        plan_repeats=True,
        lifetime_eat_days=40,
        summer_feed_days=12,
        salt=9,
    )
    state.zones[ZoneIndex.FEEDING].center_known = True
    state.zones[ZoneIndex.FEEDING].center = (100.0, -50.0)
    state.zones[ZoneIndex.BREEDING].center_known = True
    state.zones[ZoneIndex.BREEDING].center = (-80.0, 40.0)
    state.zones[ZoneIndex.PREDATOR].center_known = True
    state.zones[ZoneIndex.PREDATOR].center = (5.0, 6.0)
    return state


def _assert_idempotent(memory_size: int) -> JellyfishMemory:
    raw_memory = bytearray(memory_size)
    write_memory(raw_memory, _populated_state())
    restored = read_memory(raw_memory)
    again = bytearray(memory_size)
    write_memory(again, restored)
    assert again == raw_memory
    assert read_memory(again) == restored
    return restored


@pytest.mark.parametrize("memory_size", [64, 32, 16])
def test_packed_layouts_round_trip_on_their_grid(memory_size):
    restored = _assert_idempotent(memory_size)
    assert restored.is_initialized
    assert restored.mode == Mode.AT_FEEDING
    assert restored.position == (10.0, -20.0)
    assert restored.current_heading_steps == [0, 16384, 32768, 49152]
    assert restored.zones[ZoneIndex.FEEDING].center == (100.0, -50.0)
    assert restored.zones[ZoneIndex.BREEDING].center == (-80.0, 40.0)
    if memory_size == 16:
        # No salt byte, and lifetime is "mature plus this summer".
        assert restored.salt == 0
        assert not restored.zones[ZoneIndex.PREDATOR].center_known
        assert restored.summer_feed_days == 12
        assert restored.lifetime_eat_days == 42
    else:
        assert restored.salt == 9
        assert restored.zones[ZoneIndex.PREDATOR].center == (5.0, 6.0)
        assert restored.lifetime_eat_days == 40
        assert restored.summer_feed_days == 12
    if memory_size == 64:
        assert restored.plan_days_per_depth == [25, 0, 10, 1]
        assert restored.current_day_in_plan == 3
