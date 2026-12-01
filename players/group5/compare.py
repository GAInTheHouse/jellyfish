"""Compare the working-tree Group 5 player against an earlier version.

Each seed builds the same ocean for both versions, and each version runs alone
in its own engine, so both see identical zones, currents and start spots.

One configuration, seed by seed (set it with -M, -S, --map):

    uv run python -m players.group5.compare
    uv run python -m players.group5.compare --ref 0ceb00d --seeds 1 2 3
    uv run python -m players.group5.compare --memory 16 --days 3600

A suite of named configurations, one row each with an average at the bottom:

    uv run python -m players.group5.compare --suite            # the core suite
    uv run python -m players.group5.compare --suite all
    uv run python -m players.group5.compare --suite memory maps32
    uv run python -m players.group5.compare --list             # show every config

The baseline is a git ref (default: main) or a path to another player file:

    uv run python -m players.group5.compare --suite --ref players/group1/player.py
"""

from __future__ import annotations

import argparse
import importlib.util
import statistics
import subprocess
import tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from core.args import PLAYERS, Args, MapArgs
from core.depth import Depth
from core.geometry import torus_distance
from core.ocean import overlap_fraction
from core.player import Player
from core.runner import build_engine

_PLAYER_PATH = "players/group5/player.py"
_REPO = Path(__file__).resolve().parents[2]
_METRICS = (
    ("avg_population", "avg pop"),
    ("final_population", "final"),
    ("day_reached_100J", "day 1000"),
    ("births", "births"),
    ("deaths_predator", "eaten"),
    ("eat_days", "eat days"),
)
_EVERYONE = ["r", "e", "1", "2", "3", "4", "5", "6", "7", "8", "9", "10"]


def _layout(feeding, breeding, predator, currents=None) -> MapArgs:
    """A fixed map: zone centers, and optionally the four current directions."""
    headings = dict(zip(Depth, map(float, currents))) if currents else {}
    return MapArgs(
        feeding=feeding, breeding=breeding, predator=predator, headings=headings
    )


# Fixed maps. A string is a file under maps/; the rest are described here.
_MAPS: dict[str, str | MapArgs] = {
    "classic": "template/classic.json",
    "top_right": "template/top_right.json",
    "wraparound": "template/wraparound.json",
    # Our two class maps.
    "opposed_currents": "group5/opposed_currents.json",
    "heavy_overlap": "group5/heavy_overlap.json",
    # Every current flows from food toward the nursery, so food is upstream.
    "opposed": _layout((250, 500), (750, 500), (500, 950), (90, 80, 100, 95)),
    # Currents run east-west; food lies north of the nursery, across them.
    "orthogonal": _layout((500, 200), (500, 700), (950, 450), (85, 275, 95, 265)),
    # The predator sits between food and nursery, covering part of each.
    "overlap": _layout((300, 500), (710, 500), (505, 500)),
    # The same, with every current in one half plane so nothing can hold still.
    "overlap_drift": _layout((300, 500), (710, 500), (505, 500), (20, 60, 100, 140)),
}

# Every configuration used to evaluate the player: name -> (group, settings).
# Settings left out fall back to the command line (-M, -S, --map).
_CONFIGS: dict[str, tuple[str, dict]] = {}


def _add(group: str, name: str, **settings) -> None:
    _CONFIGS[name] = (group, settings)


for _m in (8, 32, 64):
    _add("core", f"random map, {_m} bytes", memory=_m)
for _name in ("classic", "wraparound", "heavy_overlap", "opposed_currents"):
    _add("core", f"{_name} map, 32 bytes", memory=32, map=_name)
_add("core", "1.5-year lifetime, 32 bytes", memory=32, lifetime=1.5)

for _m in (10, 12, 16, 20, 24, 128):
    _add("memory", f"random map, {_m} bytes", memory=_m)
for _m in (1, 2, 4, 6):
    _add("small", f"random map, {_m} bytes", memory=_m)
for _name in ("orthogonal", "overlap", "opposed"):
    _add("small", f"{_name} map, 4 bytes", memory=4, map=_name)

for _years in (1.0, 2.0):
    _add("lifetime", f"{_years:g}-year lifetime, 8 bytes", memory=8, lifetime=_years)
_add("lifetime", "1.5-year lifetime, 8 bytes", memory=8, lifetime=1.5)

for _name in _MAPS:
    _add("maps8", f"{_name} map, 8 bytes", memory=8, map=_name)
for _name in ("top_right", "opposed", "orthogonal", "overlap", "overlap_drift"):
    _add("maps32", f"{_name} map, 32 bytes", memory=32, map=_name)

# Every group's player in one ocean, as in class and in the CI smoke run.
for _m in (8, 32):
    _add("shared", f"all players, {_m} bytes", memory=_m, shared=True)


def _load_player(ref: str | None) -> type:
    """Load a player from the working tree (None), a git ref, or a file path."""
    if ref is None:
        source = (_REPO / _PLAYER_PATH).read_text()
    elif (_REPO / ref).is_file():
        source = (_REPO / ref).read_text()
    else:
        source = subprocess.run(
            ["git", "show", f"{ref}:{_PLAYER_PATH}"],
            cwd=_REPO,
            check=True,
            capture_output=True,
            text=True,
        ).stdout
    path = Path(tempfile.mkdtemp(prefix="group5_")) / "player.py"
    path.write_text(source)
    spec = importlib.util.spec_from_file_location("group5_compared", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return next(
        value
        for value in vars(module).values()
        if isinstance(value, type) and issubclass(value, Player) and value is not Player
    )


def _map(name: str | None) -> MapArgs | None:
    if name is None:
        return None
    layout = _MAPS[name]
    return MapArgs.read(_REPO / "maps" / layout) if isinstance(layout, str) else layout


def _settings(config: str | None, opts: argparse.Namespace) -> dict:
    """The command-line settings, overridden by the named configuration."""
    settings = {
        "memory": opts.memory,
        "lifetime": opts.lifetime,
        "map": opts.map,
        "shared": False,
    }
    if config is not None:
        settings.update(_CONFIGS[config][1])
    return settings


def _run(job: tuple[str | None, int, str | None, argparse.Namespace]) -> dict:
    ref, seed, config, opts = job
    settings = _settings(config, opts)
    player = _load_player(ref)
    key = "5" if settings["shared"] else "cmp"
    PLAYERS[key] = player
    args = Args(
        gui=False,
        seed=seed,
        players=_EVERYONE if settings["shared"] else ["cmp"],
        memory=settings["memory"],
        lifetime_years=settings["lifetime"],
        initial_jellyfish=opts.initial,
        days=opts.days,
        max_population=opts.max_population,
        map=_map(settings["map"]),
        json_only=True,
    )
    engine = build_engine(args)
    engine.run()
    group = next(g for g in engine.groups if type(g.player) is player)
    stats = group.stats.to_dict()
    history = group.stats.history
    stats["avg_population"] = round(sum(history) / len(history))
    if stats["day_reached_100J"] is None:
        stats["day_reached_100J"] = opts.days  # never reached; counts as the whole run
    stats["error"] = group.error
    return stats


def _describe(seed: int, opts: argparse.Namespace) -> str:
    """One line on the seed's layout, so outliers are easy to explain."""
    ocean = build_engine(
        Args(
            False,
            seed,
            ["r"],
            opts.memory,
            opts.lifetime,
            1,
            1,
            1,
            _map(opts.map),
            True,
        )
    ).ocean
    f, b = ocean.feeding, ocean.breeding
    gap = torus_distance(f.x, f.y, b.x, b.y)
    return (
        f"food-nursery {gap:4.0f}km, predator covers "
        f"{overlap_fraction(ocean.predator, f):3.0%} of food, "
        f"{overlap_fraction(ocean.predator, b):3.0%} of nursery"
    )


def _pick(wanted: list[str]) -> list[str]:
    """Configuration names for the groups or names asked for."""
    groups = {group for group, _ in _CONFIGS.values()}
    picked = []
    for word in wanted or ["core"]:
        if word == "all":
            picked += list(_CONFIGS)
        elif word in groups:
            picked += [name for name, (group, _) in _CONFIGS.items() if group == word]
        elif word in _CONFIGS:
            picked.append(word)
        else:
            raise SystemExit(f'unknown config or group "{word}"; see --list')
    return list(dict.fromkeys(picked))


def _suite(opts: argparse.Namespace, versions: tuple, names: dict) -> None:
    configs = _pick(opts.suite)
    jobs = [
        (ref, seed, config, opts)
        for config in configs
        for seed in opts.seeds
        for ref in versions
    ]
    with ProcessPoolExecutor() as pool:
        results = dict(zip(((r, s, c) for r, s, c, _ in jobs), pool.map(_run, jobs)))

    def mean(ref, config, key):
        return statistics.mean(results[ref, s, config][key] for s in opts.seeds)

    print(
        f"{len(opts.seeds)} seeds, {opts.days} days, cap {opts.max_population}: "
        f"{names[versions[0]]} -> {names[versions[1]]}"
    )
    header = (
        f"{'configuration':<34}{'avg pop':>16}{'final pop':>18}{'change':>9}{'wins':>6}"
    )
    print(header)
    print("-" * len(header))
    totals = []
    for config in configs:
        old_avg, new_avg = (mean(ref, config, "avg_population") for ref in versions)
        old, new = (mean(ref, config, "final_population") for ref in versions)
        wins = sum(
            results[None, s, config]["final_population"]
            > results[versions[0], s, config]["final_population"]
            for s in opts.seeds
        )
        crashed = any(results[ref, s, config]["error"] for ref, s, c, _ in jobs)
        totals.append((old_avg, new_avg, old, new))
        print(
            f"{config:<34}{old_avg:>7.0f} ->{new_avg:>6.0f}{old:>9.0f} ->{new:>6.0f}"
            f"{new - old:>+9.0f}{wins:>4}/{len(opts.seeds)}{'  CRASHED' if crashed else ''}"
        )
    print("-" * len(header))
    old_avg, new_avg, old, new = (statistics.mean(column) for column in zip(*totals))
    print(
        f"{'AVERAGE':<34}{old_avg:>7.0f} ->{new_avg:>6.0f}{old:>9.0f} ->{new:>6.0f}"
        f"{new - old:>+9.0f}"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--ref",
        default="main",
        help="baseline: a git ref or a player file path (default: main)",
    )
    parser.add_argument("--seeds", type=int, nargs="+", default=[1, 2, 3])
    parser.add_argument("-T", "--days", type=int, default=1440)
    parser.add_argument("-M", "--memory", type=int, default=8)
    parser.add_argument("-S", "--lifetime", type=float, default=3.0)
    parser.add_argument("-J", "--initial", type=int, default=10)
    parser.add_argument("--max_population", type=int, default=20000)
    parser.add_argument("--map", choices=sorted(_MAPS), help="a fixed map")
    parser.add_argument(
        "--suite",
        nargs="*",
        metavar="NAME",
        help="run named configs or groups (default group: core; 'all' for everything)",
    )
    parser.add_argument("--list", action="store_true", help="list the configs and exit")
    opts = parser.parse_args()

    if opts.list:
        for name, (group, _) in _CONFIGS.items():
            print(f"{group:<10}{name}")
        return

    versions = (opts.ref, None)
    names = {opts.ref: f"old ({opts.ref})", None: "new (working tree)"}
    if opts.suite is not None:
        _suite(opts, versions, names)
        return

    jobs = [(ref, seed, None, opts) for seed in opts.seeds for ref in versions]
    with ProcessPoolExecutor() as pool:
        results = list(pool.map(_run, jobs))
    by_job = {(ref, seed): r for (ref, seed, _, _), r in zip(jobs, results)}

    header = f"{'seed':>4}  {'version':<22}" + "".join(
        f"{label:>10}" for _, label in _METRICS
    )
    print(header)
    print("-" * len(header))
    for seed in opts.seeds:
        print(f"{seed:>4}  {_describe(seed, opts)}")
        for ref in versions:
            r = by_job[ref, seed]
            row = "".join(f"{r[key]:>10}" for key, _ in _METRICS)
            note = f"  CRASHED: {r['error']}" if r["error"] else ""
            print(f"{'':>4}  {names[ref][:22]:<22}{row}{note}")
    print("-" * len(header))
    for ref in versions:
        means = "".join(
            f"{statistics.mean(by_job[ref, s][key] for s in opts.seeds):>10.0f}"
            for key, _ in _METRICS
        )
        print(f"{'mean':>4}  {names[ref][:22]:<22}{means}")
    new_avg = [by_job[None, s]["avg_population"] for s in opts.seeds]
    old_avg = [by_job[opts.ref, s]["avg_population"] for s in opts.seeds]
    wins = sum(n > o for n, o in zip(new_avg, old_avg))
    ties = sum(n == o for n, o in zip(new_avg, old_avg))
    print(
        f"\nnew beats old on average population in {wins}/{len(opts.seeds)} seeds ({ties} ties)"
    )
    print(
        "(day 1000 = first day with 1000 jellyfish; runs that never get there show the run length)"
    )


if __name__ == "__main__":
    main()
