import random
from math import hypot

import pytest

from core.args import Args
from core.current import Current
from core.depth import Depth
from core.runner import build_engine
from players.group8 import genes, navigation, zones
from players.group8.memory import TIERS, State, layout_for, load, save


@pytest.mark.parametrize("size", [*range(1, 20), 64, 108, 1024])
def test_runs_at_every_memory_size(size):
    args = Args(False, 3, ["8"], size, 2.0, 5, 450, 30, None, True)
    engine = build_engine(args)
    engine.run()
    assert engine.groups[0].error is None


@pytest.mark.parametrize("minimum,layout", TIERS)
def test_layout_fits_and_round_trips(minimum, layout):
    assert layout.bits <= 8 * minimum
    assert layout_for(minimum) == layout
    rng = random.Random(0)
    state = State(
        pos=(123.0, 877.0),
        headings=(0.0, 90.0, None, 270.0),
        feed=(500.0, 250.0),
        feed_known=True,
        pred=(750.0, 625.0),
        was_breed=True,
    )
    memory = bytearray(minimum)
    save(memory, layout, state, rng)
    out = load(memory, layout)
    step = 1000 / (1 << min(layout.pos, layout.feed, layout.pred))
    for name in ("pos", "feed", "pred"):
        for got, want in zip(getattr(out, name), getattr(state, name)):
            assert abs(got - want) <= step
    assert out.headings[2] is None
    assert out.feed_known and out.was_breed and not out.was_feed
    assert len(memory) == minimum


def test_stored_values_do_not_wander():
    layout = layout_for(8)
    rng = random.Random(0)
    memory = bytearray(8)
    save(memory, layout, State(pos=(123.4, 567.8)), rng)
    first = load(memory, layout).pos
    for _ in range(500):
        save(memory, layout, load(memory, layout), rng)
    assert load(memory, layout).pos == first


def velocities(*headings):
    return {int(d): Current(d, h).velocity for d, h in zip(Depth, headings)}


def test_min_drift():
    assert navigation.min_drift(velocities(0, 90, 180, 270)) == (0.0, 0.0)
    assert hypot(*navigation.min_drift(velocities(90, 90, 90, 90))) == 5


def test_plan_combines_two_currents():
    v = velocities(90, 180, 0, 270)  # surface east, shallow south
    route = navigation.plan((0, 0), [(200, 100)], v)
    assert route.days == pytest.approx(10)  # 5 days east and 5 days south


def test_plan_orders_legs_around_predator():
    v = velocities(90, 180, 0, 270)
    pred = (400.0, 0.0)  # sits on the eastward leg from the origin
    route = navigation.plan((0, 0), [(400, 400)], v, pred, weight=100)
    assert route.depth == Depth.SHALLOW  # go south first


def test_plan_survives_parallel_currents():
    v = velocities(90, 90, 90, 90)
    assert navigation.plan((0, 0), [(0, 500)], v) is None
    assert navigation.greedy((0, 0), (0, 500), v).depth in v


def test_zone_estimate_converges_over_visits():
    rng = random.Random(1)
    true = (500.0, 500.0)
    estimate = (620.0, 380.0)
    for _ in range(600):
        pos = (rng.uniform(250, 750), rng.uniform(150, 850))
        inside = hypot(pos[0] - true[0], pos[1] - true[1]) <= 200
        # no step information: only the inside / outside sensor
        estimate = zones.refine(estimate, pos, (0.0, 0.0), inside, inside)
    assert hypot(estimate[0] - 500, estimate[1] - 500) < 40


def test_genes_default_and_mutation_stay_in_range():
    assert genes.decode(0, 6) == genes.decode(0, 0)
    rng = random.Random(0)
    g = 0
    for _ in range(200):
        g = genes.mutate(g, 3, rng)
        assert 0 <= g < 8
    assert genes.mutate(0, 0, rng) == 0
