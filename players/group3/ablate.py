"""Compare group 3 strategies one at a time and stacked.

Each row is one headless ocean. The score used to call a variant better than
``baseline`` on a scenario is, in order: still alive, more births, fewer
predator deaths, an earlier day reaching 10× the starting population.

Usage (from the repository root):
    python players/group3/ablate.py --suite unit-maps
    python players/group3/ablate.py --suite smoke
    python players/group3/ablate.py --suite all
"""

from __future__ import annotations

import argparse
import csv
import itertools
import os
import random
import statistics
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from core.depth import Depth
from core.engine import Engine, Group, SimConfig
from core.geometry import torus_distance, wrap
from core.ocean import Ocean
from core.runner import spawn_points
from core.stats import GroupStats
from players.group3.memory import Mode, ZoneIndex, read_memory
from players.group3.player import Player3
from players.group3.strategies import CORE_STRATEGY_NAMES

RESULTS_DIRECTORY = Path(__file__).resolve().parent / "results"
FRIENDLY_HEADINGS = {
    Depth.SURFACE: 135.0,
    Depth.SHALLOW: 315.0,
    Depth.MEDIUM: 45.0,
    Depth.DEEP: 225.0,
}
EAST_HEADINGS = {
    Depth.SURFACE: 90.0,
    Depth.SHALLOW: 0.0,
    Depth.MEDIUM: 180.0,
    Depth.DEEP: 270.0,
}

# Smoke matrix: every switch combination on the maps that define each change.
SMOKE_SCENARIOS = (
    "friendly",
    "short-hop",
    "breed-overlap",
    "corridor",
    "comb-hits-predator",
    "loiter-half-plane",
    "wrapped-zone",
)
# The other oceans, run for baseline, each switch alone, and the cumulative stacks.
EDGE_SCENARIOS = (
    "classic",
    "long-hop",
    "miss-this-winter",
    "torus-shortcut",
    "feed-overlap",
    "both-overlap",
    "grazing",
    "single-jelly",
    "big-flock",
    "half-plane-stagger",
    "near-singular",
    "upwind",
)
INDIVIDUAL_VARIANTS = ("baseline", "season", "predator", "stagger", "linalg")
CUMULATIVE_VARIANTS = (
    "season",
    "season+predator",
    "season+predator+stagger",
    "full",
)
INTERACTION_VARIANTS = (
    "predator+stagger",
    "season+linalg",
    "predator+linalg",
)
MEDIAN_SCENARIOS = ("breed-overlap", "comb-hits-predator")
MEDIAN_VARIANTS = ("baseline", "predator", "stagger", "full")
CONFIRMATION_VARIANTS = INDIVIDUAL_VARIANTS + (
    "season+predator",
    "season+predator+stagger",
    "full",
)


def _headings(*degrees: float) -> dict[Depth, float]:
    return {depth: degrees[index] for index, depth in enumerate(Depth)}


def _scenario(**fields) -> dict:
    base = {
        "population": 10,
        "days": 1080,
        "lifetime": 3.0,
        "memory": 1024,
        "cap": 200,
        "random_ocean": False,
        "headings": FRIENDLY_HEADINGS,
    }
    base.update(fields)
    return base


SCENARIOS: dict[str, dict] = {
    "friendly": _scenario(
        feeding=(250.0, 250.0), breeding=(750.0, 700.0), predator=(250.0, 750.0)
    ),
    "classic": _scenario(
        feeding=(250.0, 250.0), breeding=(750.0, 700.0), predator=(520.0, 480.0)
    ),
    "short-hop": _scenario(
        feeding=(200.0, 300.0), breeding=(620.0, 300.0), predator=(620.0, 900.0)
    ),
    "long-hop": _scenario(
        feeding=(100.0, 150.0),
        breeding=(100.0, 700.0),
        predator=(550.0, 150.0),
        headings=_headings(78, 84, 90, 94),
    ),
    "miss-this-winter": _scenario(
        # Every current points north, and breeding is down-wind the long way,
        # so the trip is past 200 days and year-1 winter is unreachable.
        feeding=(500.0, 500.0),
        breeding=(200.0, 0.0),
        predator=(800.0, 800.0),
        headings=_headings(0, 8, 16, 24),
        lifetime=5.0,
        days=1440,
    ),
    "torus-shortcut": _scenario(
        # 420 km the short way, 580 km the long way: legal and still a wrap.
        feeding=(40.0, 500.0),
        breeding=(460.0, 500.0),
        predator=(250.0, 100.0),
    ),
    "breed-overlap": _scenario(
        # 165 km keeps the breeding center inside the predator and the overlap
        # just under the simulator's 50% cap (80 km would be rejected).
        feeding=(250.0, 200.0),
        breeding=(700.0, 500.0),
        predator=(865.0, 500.0),
    ),
    "feed-overlap": _scenario(
        feeding=(250.0, 500.0), breeding=(250.0, 950.0), predator=(415.0, 500.0)
    ),
    "both-overlap": _scenario(
        feeding=(150.0, 500.0), breeding=(720.0, 500.0), predator=(435.0, 500.0)
    ),
    "corridor": _scenario(
        feeding=(100.0, 400.0), breeding=(100.0, 850.0), predator=(100.0, 625.0)
    ),
    "grazing": _scenario(
        feeding=(500.0, 90.0), breeding=(500.0, 500.0), predator=(880.0, 500.0)
    ),
    "comb-hits-predator": _scenario(
        feeding=(250.0, 800.0),
        breeding=(250.0, 250.0),
        predator=(650.0, 250.0),
        headings=EAST_HEADINGS,
        population=20,
    ),
    "single-jelly": _scenario(
        feeding=(250.0, 800.0),
        breeding=(250.0, 250.0),
        predator=(650.0, 250.0),
        headings=EAST_HEADINGS,
        population=1,
    ),
    "big-flock": _scenario(
        feeding=(250.0, 800.0),
        breeding=(250.0, 250.0),
        predator=(650.0, 250.0),
        headings=EAST_HEADINGS,
        population=40,
    ),
    "half-plane-stagger": _scenario(
        feeding=(250.0, 250.0),
        breeding=(750.0, 700.0),
        predator=(250.0, 750.0),
        headings=_headings(0, 15, 30, 45),
    ),
    "loiter-half-plane": _scenario(
        feeding=(250.0, 250.0),
        breeding=(750.0, 700.0),
        predator=(250.0, 750.0),
        headings=_headings(0, 10, 20, 30),
    ),
    "near-singular": _scenario(
        feeding=(250.0, 250.0),
        breeding=(750.0, 700.0),
        predator=(250.0, 750.0),
        headings=_headings(0, 180, 0.5, 180.5),
    ),
    "wrapped-zone": _scenario(
        feeding=(960.0, 60.0), breeding=(450.0, 520.0), predator=(100.0, 950.0)
    ),
    "upwind": _scenario(
        feeding=(200.0, 500.0),
        breeding=(700.0, 500.0),
        predator=(700.0, 100.0),
        headings=_headings(80, 85, 90, 95),
    ),
    "random": _scenario(random_ocean=True, days=3600, cap=2000, population=10),
}


def all_switch_combinations() -> list[str]:
    variants = ["baseline"]
    for width in range(1, len(CORE_STRATEGY_NAMES) + 1):
        for names in itertools.combinations(CORE_STRATEGY_NAMES, width):
            variants.append("+".join(names) if len(names) < 4 else "full")
    return variants


@dataclass(frozen=True)
class Job:
    scenario: str
    variant: str
    seed: int
    memory: int
    days: int
    population: int
    lifetime: float
    cap: int


def _build_world(job: Job):
    scenario = SCENARIOS[job.scenario]
    map_rng = random.Random(job.seed)
    if scenario["random_ocean"]:
        ocean = Ocean.generate(map_rng)
        starts = spawn_points(map_rng, ocean, job.population)
    else:
        ocean = Ocean.generate(
            map_rng,
            feeding=scenario["feeding"],
            breeding=scenario["breeding"],
            predator=scenario["predator"],
            headings=scenario["headings"],
        )
        starts = spawn_points(random.Random(job.seed + 10_000), ocean, job.population)
    return ocean, starts


def _empty_row(job: Job, error: str) -> dict:
    return {
        "scenario": job.scenario,
        "variant": job.variant,
        "seed": job.seed,
        "initial_jellyfish": job.population,
        "lifetime_years": job.lifetime,
        "days": job.days,
        "memory_bytes": job.memory,
        "cap": job.cap,
        "final_population": 0,
        "peak_population": 0,
        "births": 0,
        "deaths_predator": 0,
        "deaths_age": 0,
        "eat_days": 0,
        "extinct_day": None,
        "day_reached_10J": None,
        "day_reached_100J": None,
        "error": error,
        "first_birth_day": None,
        "originals_alive_day_360": None,
        "year1_predator_deaths": None,
        "later_predator_deaths": None,
        "first_breeding_entry_day": None,
        "first_breeding_entry_doy": None,
        "feeding_center_error_km": None,
        "breeding_center_error_km": None,
        "dead_reckoning_error_km": None,
        "generation1_position_spread_km": None,
    }


def run_job(job: Job) -> dict:
    """One simulation. Top-level so a process pool can call it."""
    try:
        return _run_job(job)
    except Exception as exc:  # noqa: BLE001 - one bad map must not drop the table
        return _empty_row(job, f"{type(exc).__name__}: {exc}")


def _run_job(job: Job) -> dict:
    ocean, starts = _build_world(job)
    lifetime_days = max(1, round(job.lifetime * 360))
    player = Player3(
        job.memory,
        lifetime_days,
        random.Random(f"{job.seed}:player"),
        job.variant,
    )
    group = Group(
        0,
        "3",
        "Group 3",
        player,
        random.Random(f"{job.seed}:world"),
        GroupStats(initial=job.population),
    )
    config = SimConfig(
        memory_size=job.memory,
        lifetime_days=lifetime_days,
        initial_jellyfish=job.population,
        days=job.days,
        max_population=job.cap,
    )
    engine = Engine(ocean, [group], config, starts)
    starts_by_id = {
        jellyfish.id: (jellyfish.x, jellyfish.y) for jellyfish in group.alive
    }
    first_birth_day = None
    breeding_entry_day = None
    breeding_entry_doy = None
    year1_deaths = None
    originals_alive = None
    dead_reckoning_error = None
    feeding_error = None
    breeding_error = None
    generation_spread = None

    while engine.t < job.days and group.population > 0:
        simulated_day = engine.t + 1
        simulated_doy = engine.day_of_year
        engine.step()
        if breeding_entry_day is None:
            for jellyfish in group.alive:
                if jellyfish.generation != 0:
                    continue
                if not ocean.breeding.contains(jellyfish.x, jellyfish.y):
                    continue
                state = read_memory(jellyfish.memory)
                if state.mode in (Mode.TRAVEL_TO_BREEDING, Mode.AT_BREEDING):
                    breeding_entry_day = simulated_day
                    breeding_entry_doy = simulated_doy
                    break
        if generation_spread is None and any(
            jellyfish.generation == 1 for jellyfish in group.alive
        ):
            points = [
                (jellyfish.x, jellyfish.y)
                for jellyfish in group.alive
                if jellyfish.generation == 1
            ]
            generation_spread = _spread(points)
        if first_birth_day is None and group.stats.births > 0:
            first_birth_day = engine.t
        if engine.t == 360:
            year1_deaths = group.stats.deaths_predator
            originals_alive = sum(
                jellyfish.generation == 0 for jellyfish in group.alive
            )
            dead_reckoning_error, feeding_error, breeding_error = _memory_errors(
                group, starts_by_id, ocean
            )
        if group.population == 0:
            break

    if year1_deaths is None:
        year1_deaths = group.stats.deaths_predator
        originals_alive = 0 if engine.t <= 360 else originals_alive
    later_deaths = group.stats.deaths_predator - year1_deaths
    stats = group.stats.to_dict()
    return {
        "scenario": job.scenario,
        "variant": job.variant,
        "seed": job.seed,
        "initial_jellyfish": job.population,
        "lifetime_years": job.lifetime,
        "days": job.days,
        "memory_bytes": job.memory,
        "cap": job.cap,
        "final_population": stats["final_population"],
        "peak_population": stats["peak_population"],
        "births": stats["births"],
        "deaths_predator": stats["deaths_predator"],
        "deaths_age": stats["deaths_age"],
        "eat_days": stats["eat_days"],
        "extinct_day": stats["extinct_day"],
        "day_reached_10J": stats["day_reached_10J"],
        "day_reached_100J": stats["day_reached_100J"],
        "error": group.error,
        "first_birth_day": first_birth_day,
        "originals_alive_day_360": originals_alive,
        "year1_predator_deaths": year1_deaths,
        "later_predator_deaths": later_deaths,
        "first_breeding_entry_day": breeding_entry_day,
        "first_breeding_entry_doy": breeding_entry_doy,
        "feeding_center_error_km": feeding_error,
        "breeding_center_error_km": breeding_error,
        "dead_reckoning_error_km": dead_reckoning_error,
        "generation1_position_spread_km": generation_spread,
    }


def _spread(points: list[tuple[float, float]]) -> float:
    if len(points) < 2:
        return 0.0
    anchor = points[0]
    distances = [
        torus_distance(anchor[0], anchor[1], point[0], point[1]) for point in points[1:]
    ]
    return statistics.fmean(distances)


def _memory_errors(group: Group, starts_by_id: dict, ocean: Ocean):
    """Max dead-reckoning error and zone-center error for originals, in km."""
    dead_errors = []
    feeding_errors = []
    breeding_errors = []
    for jellyfish in group.alive:
        if jellyfish.generation != 0 or jellyfish.id not in starts_by_id:
            continue
        state = read_memory(jellyfish.memory)
        start_x, start_y = starts_by_id[jellyfish.id]
        believed_x = wrap(start_x + state.position[0])
        believed_y = wrap(start_y + state.position[1])
        dead_errors.append(
            torus_distance(believed_x, believed_y, jellyfish.prev_x, jellyfish.prev_y)
        )
        for zone_index, zone, bucket in (
            (ZoneIndex.FEEDING, ocean.feeding, feeding_errors),
            (ZoneIndex.BREEDING, ocean.breeding, breeding_errors),
        ):
            knowledge = state.zones[zone_index]
            if not knowledge.center_known:
                continue
            center_x = wrap(start_x + knowledge.center[0])
            center_y = wrap(start_y + knowledge.center[1])
            bucket.append(torus_distance(center_x, center_y, zone.x, zone.y))
    return (
        max(dead_errors) if dead_errors else None,
        max(feeding_errors) if feeding_errors else None,
        max(breeding_errors) if breeding_errors else None,
    )


def _job_from_scenario(
    name: str,
    variant: str,
    seed: int,
    memory: int | None = None,
    days: int | None = None,
    lifetime: float | None = None,
    cap: int | None = None,
) -> Job:
    scenario = SCENARIOS[name]
    return Job(
        scenario=name,
        variant=variant,
        seed=seed,
        memory=scenario["memory"] if memory is None else memory,
        days=scenario["days"] if days is None else days,
        population=scenario["population"],
        lifetime=scenario["lifetime"] if lifetime is None else lifetime,
        cap=scenario["cap"] if cap is None else cap,
    )


def build_jobs(suite: str) -> list[Job]:
    jobs: list[Job] = []
    if suite in ("smoke", "all"):
        for scenario, variant in itertools.product(
            SMOKE_SCENARIOS, all_switch_combinations()
        ):
            jobs.append(_job_from_scenario(scenario, variant, seed=1))
    if suite in ("edges", "all"):
        variants = list(dict.fromkeys(INDIVIDUAL_VARIANTS + CUMULATIVE_VARIANTS))
        for scenario, variant in itertools.product(EDGE_SCENARIOS, variants):
            jobs.append(_job_from_scenario(scenario, variant, seed=1))
    if suite in ("medians", "all"):
        for scenario, variant, seed in itertools.product(
            MEDIAN_SCENARIOS, MEDIAN_VARIANTS, range(1, 6)
        ):
            jobs.append(_job_from_scenario(scenario, variant, seed=seed))
    if suite in ("memory", "all"):
        for scenario, variant, memory in itertools.product(
            ("friendly", "breed-overlap"),
            ("baseline", "full"),
            (1024, 64, 32, 16, 8, 262),
        ):
            jobs.append(
                _job_from_scenario(scenario, variant, seed=1, memory=memory, days=1440)
            )
        jobs.append(
            _job_from_scenario(
                "friendly", "full", seed=1, memory=16, days=1800, lifetime=5.0
            )
        )
        for memory in (1024, 64, 32):
            jobs.append(
                _job_from_scenario(
                    "random", "full", seed=2, memory=memory, days=1440, cap=200
                )
            )
    if suite in ("confirmation", "all"):
        for variant, seed in itertools.product(CONFIRMATION_VARIANTS, range(1, 6)):
            jobs.append(
                _job_from_scenario("random", variant, seed=seed, days=3600, cap=2000)
            )
    # The same (scenario, variant, seed, memory, days) can be requested twice.
    unique = {}
    for job in jobs:
        unique[
            (
                job.scenario,
                job.variant,
                job.seed,
                job.memory,
                job.days,
                job.lifetime,
                job.cap,
            )
        ] = job
    return list(unique.values())


def write_csv(rows: list[dict], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def _median(values: list[float | None]) -> float | None:
    present = [value for value in values if value is not None]
    if not present:
        return None
    return statistics.median(present)


def summarize(rows: list[dict]) -> None:
    """Print median outcomes and whether each variant beats baseline."""
    groups: dict[tuple, list[dict]] = {}
    for row in rows:
        groups.setdefault((row["scenario"], row["variant"]), []).append(row)
    scenarios = list(dict.fromkeys(row["scenario"] for row in rows))
    print(
        f"rows: {len(rows)}  crashed: {sum(row['error'] is not None for row in rows)}"
    )
    for scenario in scenarios:
        baseline_rows = groups.get((scenario, "baseline"))
        print(f"\n{scenario}")
        for variant in dict.fromkeys(
            row["variant"] for row in rows if row["scenario"] == scenario
        ):
            sample = groups[(scenario, variant)]
            births = _median([row["births"] for row in sample])
            eaten = _median([row["deaths_predator"] for row in sample])
            survived = _median([1 if _survived(row) else 0 for row in sample])
            day10 = _median([row["day_reached_10J"] for row in sample])
            verdict = ""
            if baseline_rows and variant != "baseline":
                verdict = " win" if _better(sample, baseline_rows) else " loss"
            day_text = "-" if day10 is None else str(int(day10))
            print(
                f"  {variant:<28} survived {survived}  births {births}  "
                f"eaten {eaten}  10J {day_text}{verdict}"
            )


def _survived(row: dict) -> bool:
    return (
        row["error"] is None
        and row["extinct_day"] is None
        and row["final_population"] > 0
    )


def _better(sample: list[dict], baseline: list[dict]) -> bool:
    """True when the median score beats baseline on the plan's order."""

    def key(rows: list[dict]):
        survived = _median([1 if _survived(row) else 0 for row in rows]) or 0
        births = _median([row["births"] for row in rows]) or 0
        eaten = _median([row["deaths_predator"] for row in rows]) or 0
        day10_values = [
            row["day_reached_10J"] for row in rows if row["day_reached_10J"]
        ]
        day10 = statistics.median(day10_values) if day10_values else 10**9
        return (survived, births, -eaten, -day10)

    return key(sample) > key(baseline)


def validate_scenarios() -> None:
    for name, scenario in SCENARIOS.items():
        if scenario["random_ocean"]:
            continue
        try:
            Ocean.generate(
                random.Random(0),
                feeding=scenario["feeding"],
                breeding=scenario["breeding"],
                predator=scenario["predator"],
                headings=scenario["headings"],
            )
        except ValueError as exc:
            raise ValueError(f"{name}: {exc}") from exc


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--suite",
        choices=("smoke", "edges", "medians", "memory", "confirmation", "all"),
        default="smoke",
    )
    parser.add_argument(
        "--variants",
        nargs="+",
        default=None,
        help="Only run these switch sets, for example: season predator full",
    )
    parser.add_argument("--workers", type=int, default=None)
    parser.add_argument("--output", type=Path, default=None)
    arguments = parser.parse_args()
    validate_scenarios()
    jobs = build_jobs(arguments.suite)
    if arguments.variants:
        selected = set(arguments.variants)
        jobs = [job for job in jobs if job.variant in selected]
    print(f"{len(jobs)} runs in suite {arguments.suite}", flush=True)
    workers = arguments.workers or os.cpu_count() or 1
    rows: list[dict] = []
    with ProcessPoolExecutor(max_workers=workers) as pool:
        pending = [pool.submit(run_job, job) for job in jobs]
        for index, future in enumerate(as_completed(pending), start=1):
            rows.append(future.result())
            if index % 20 == 0 or index == len(jobs):
                print(f"{index}/{len(jobs)}", flush=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    path = arguments.output or (
        RESULTS_DIRECTORY / f"ablation_{arguments.suite}_{timestamp}.csv"
    )
    if rows:
        write_csv(rows, path)
    summarize(rows)
    print(f"results written to {path}")


if __name__ == "__main__":
    main()
