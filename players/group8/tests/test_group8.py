import random
from math import hypot

import pytest

from core.args import Args
from core.current import Current
from core.depth import Depth
from core.runner import build_engine
from players.group8 import extras, genes, homing, navigation, zones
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


def test_safe_aims_find_the_uncovered_sliver():
    center, pred = (500.0, 500.0), (338.0, 500.0)  # covers about half the zone
    covered = [center, (400.0, 500.0)]
    aims = navigation.safe_aims(center, covered, pred)
    assert aims
    for aim in aims:
        assert hypot(*navigation.delta(center, aim)) < 200
        assert hypot(*navigation.delta(pred, aim)) > 200


def test_safe_aims_leave_clear_zones_alone():
    aims = [(500.0, 500.0), (400.0, 500.0)]
    assert navigation.safe_aims(aims[0], aims, (0.0, 0.0)) is aims
    assert navigation.safe_aims(aims[0], aims, None) is aims


def test_plan_still_routes_when_no_safe_route_meets_the_deadline():
    v = velocities(90, 180, 0, 270)
    aims, pred = [(400, 400)], (400.0, 0.0)
    normal = navigation.plan((0, 0), aims, v, pred, weight=30)
    assert navigation.plan((0, 0), aims, v, pred, weight=30, deadline=0) == normal


def test_single_bit_gene_chooses_temperament():
    cautious, bold = genes.decode(0, 1), genes.decode(1, 1)
    assert cautious == genes.decode(0, 0)
    assert bold.predator_weight < cautious.predator_weight
    assert bold.margin < 0 < cautious.margin


@pytest.mark.parametrize("size,layout", homing.LAYOUTS.items())
def test_homing_layout_fits(size, layout):
    assert layout.bits <= 8 * size


@pytest.mark.parametrize("size", [22, 47, 48, 72, 85, 98, 150, 184, 1024])
def test_extras_fit_and_round_trip(size):
    features = extras.features_for(size)
    assert extras.OFFSET * 8 + features.bits <= size * 8
    rng = random.Random(0)
    extra = extras.Extra(features)
    if features.crossings:
        extra.points[extras.FEED] = [(125.0, 250.0), (500.0, 750.0)]
    if features.visited:
        extra.visited = 0b1011
    if features.trip:
        extra.days_to = [33, 44]
    if features.spot:
        extra.best, extra.spot = 20, (250.0, 125.0)
    memory = bytearray(size)
    extras.save(memory, extra, rng)
    assert extras.load(memory, features) == extra
    assert len(memory) == size and not any(memory[: extras.OFFSET])


def test_fit_center_solves_from_edge_points():
    points = [(700.0, 500.0), (500.0, 700.0), (300.0, 500.0)]
    center = extras.fit_center((560.0, 430.0), points)
    assert hypot(center[0] - 500, center[1] - 500) < 5
