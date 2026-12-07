from pathlib import Path
from random import Random

from core.args import Args, MapArgs
from core.current import Current
from core.depth import Depth
from core.runner import build_engine
from core.seasons import Season
from core.snapshot import JellyfishSnapshot
from players.group9.compact import CompactPolicy
from players.group9.navigation import distance, travel_plan
from players.group9.player import Player9


def summer_snapshot(
    memory: bytearray, depth: Depth, heading: float, *, feeding: bool = False
) -> JellyfishSnapshot:
    current = Current(depth, heading)
    return JellyfishSnapshot(
        day_of_year=100,
        year=1,
        season=Season.SUMMER,
        birth_day_of_year=1,
        birth_year=1,
        depth=depth,
        heading=heading,
        speed=depth.speed,
        velocity=current.velocity,
        in_feeding_zone=feeding,
        in_breeding_zone=False,
        in_predator_zone=False,
        reproduction_capacity=0,
        memory=memory,
    )


def test_one_byte_remembers_a_successful_return_current():
    memory = bytearray(1)
    player = Player9(1, 1080, Random(0))
    inside = summer_snapshot(memory, Depth.MEDIUM, 0, feeding=True)
    assert player.act(inside).depth == Depth.DEEP

    exited = summer_snapshot(memory, Depth.DEEP, 0)
    assert player.act(exited).depth == Depth.MEDIUM
    assert player.act(summer_snapshot(memory, Depth.MEDIUM, 0)).depth == Depth.SHALLOW
    assert (
        player.act(summer_snapshot(memory, Depth.SHALLOW, 180)).depth == Depth.SHALLOW
    )
    returned = summer_snapshot(memory, Depth.SHALLOW, 180, feeding=True)
    assert player.act(returned).depth == Depth.SHALLOW
    assert player.act(returned._replace(day_of_year=101)).depth == Depth.SHALLOW
    assert player.act(returned._replace(day_of_year=102)).depth == Depth.DEEP
    assert player.act(exited).depth == Depth.SHALLOW
    assert len(memory) == 1


def test_one_byte_search_checks_deep_when_other_currents_are_parallel():
    memory = bytearray([1])  # Surface sweep has just run out.
    player = Player9(1, 1080, Random(0))
    assert player.act(summer_snapshot(memory, Depth.SURFACE, 90)).depth == Depth.SHALLOW
    assert player.act(summer_snapshot(memory, Depth.SHALLOW, 270)).depth == Depth.MEDIUM
    assert player.act(summer_snapshot(memory, Depth.MEDIUM, 90)).depth == Depth.DEEP
    deep = summer_snapshot(memory, Depth.DEEP, 180)
    for _ in range(25):
        assert player.act(deep).depth == Depth.DEEP


def test_compact_policy_finds_food_when_only_deep_crosses_lanes():
    path = Path(__file__).resolve().parents[3] / "maps/slow_lane.json"
    args = Args(False, 1, ["9"], 8, 3, 10, 180, 50, MapArgs.read(path), True)
    engine = build_engine(args)
    engine.run()
    assert engine.groups[0].error is None
    assert engine.groups[0].stats.eat_days > 0


def test_compact_shortcut_skips_a_fast_current_through_danger():
    goal = (85, 0)
    currents = ((10, 0), (0, 5), (0, -2.5), (-1.25, 0))
    assert CompactPolicy._quick_course(goal, None, currents, False) == Depth.SURFACE
    assert CompactPolicy._quick_course(goal, (40, 0), currents, False) is None


def test_compact_paces_the_first_feeding_trip_for_a_single_winter():
    # Northbound Surface and Deep, with the feeding area farther north.
    memory = bytearray([0xE1, 0x1C, 128, 31, 0, 0, 0, 0])
    approach = summer_snapshot(memory, Depth.SURFACE, 0)._replace(
        day_of_year=31, year=2, season=Season.SPRING, birth_day_of_year=273
    )

    short_lived = Player9(8, 396, Random(0))
    assert (
        short_lived.act(approach._replace(memory=bytearray(memory))).depth == Depth.DEEP
    )

    long_lived = Player9(8, 1080, Random(0))
    assert (
        long_lived.act(approach._replace(memory=bytearray(memory))).depth
        == Depth.SURFACE
    )


def test_compact_pacing_preserves_approaches_with_reversible_flow():
    # The other two currents point 120 and 240 degrees away from Surface.
    memory = bytearray([0x61, 0x1B, 128, 31, 0, 0, 0, 0])
    approach = summer_snapshot(memory, Depth.SURFACE, 0)._replace(
        day_of_year=31, year=2, season=Season.SPRING, birth_day_of_year=273
    )
    assert Player9(8, 396, Random(0)).act(approach).depth == Depth.SURFACE


def test_compact_keeps_ordinary_pace_with_nearly_parallel_currents():
    memory = bytearray([0x21, 0x1F, 128, 31, 0, 0, 0, 0])
    approach = summer_snapshot(memory, Depth.SURFACE, 0)._replace(
        day_of_year=31, year=2, season=Season.SPRING, birth_day_of_year=273
    )
    assert Player9(8, 396, Random(0)).act(approach).depth == Depth.SURFACE


def test_mapped_route_can_wrap_using_parallel_currents():
    start = (880, 100)
    target = (320, 100)
    velocities = ((40, 0), (20, 0), (10, 0), (5, 0))
    plan = travel_plan(start, target, velocities, deadline=9)
    assert plan is not None
    first, first_days, _, second_days = plan
    assert first == Depth.SURFACE
    assert 0 < first_days <= 9
    assert second_days == 0
    assert distance((start[0] + first_days * 40, start[1]), target) <= 160
