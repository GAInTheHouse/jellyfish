"""Ablation study for Player 6: old vs new memory layout, one piece at a time.

Every variant runs alone in the same set of oceans (same seeds), so rows
with the same seed are directly comparable.

Usage (from the repository root):
    uv run python -m players.group6.ablate
    uv run python -m players.group6.ablate --seeds 30 --days 1800 --cap 2000
    uv run python -m players.group6.ablate --only new_full new_no_ride_drift

Writes two files to players/group6/results/:
    ablation_<timestamp>.csv           one row per variant per seed
    ablation_<timestamp>_summary.csv   one row per variant
"""

from __future__ import annotations

import argparse
import csv
import itertools
import os
import statistics
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime
from math import hypot
from pathlib import Path

from core.args import Args
from core.depth import Depth
from core.ocean import overlap_fraction
from core.runner import build_engine

RESULTS_DIRECTORY = Path(__file__).resolve().parent / "results"


@dataclass(frozen=True)
class Variant:
    name: str
    family: str  # "old" | "new" | "ablation"
    mode: str  # Player6.MODE
    memory: int  # bytes given to every jellyfish (-M)
    bytes_used: int  # bytes the strategy actually reads and writes
    description: str
    switches: dict = field(default_factory=dict)  # CompactBrain overrides


FULL = 10  # bytes for the complete new layout

VARIANTS = (
    # --- old layout, at the sizes where its behaviour changes
    Variant("old_8", "old", "legacy", 8, 1, "Old layout, default memory: random walk"),
    Variant(
        "old_19", "old", "legacy", 19, 19, "Old layout: position + currents, no map"
    ),
    Variant(
        "old_85", "old", "legacy", 85, 85, "Old layout: zone map by circle fitting"
    ),
    Variant("old_185", "old", "legacy", 185, 185, "Old layout: + 10x10 visit grid"),
    Variant("old_536", "old", "legacy", 536, 536, "Old layout: everything"),
    # --- new layout
    Variant("new_8", "new", "compact", 8, 8, "New layout without the predator vector"),
    Variant("new_full", "new", "compact", FULL, 10, "New layout, all 10 bytes"),
    # --- new layout with one piece removed
    Variant(
        "new_no_predator_map",
        "ablation",
        "compact",
        FULL,
        8,
        "Predator vector unused",
        {"predator_map": False},
    ),
    Variant(
        "new_no_remainder",
        "ablation",
        "compact",
        FULL,
        10,
        "Leftover-movement bits unused (random rounding only)",
        {"carry_remainder": False},
    ),
    Variant(
        "new_no_refine",
        "ablation",
        "compact",
        FULL,
        10,
        "Zone vectors never corrected after first sighting",
        {"refine": False},
    ),
    Variant(
        "new_no_wrap_routes",
        "ablation",
        "compact",
        FULL,
        10,
        "Planner ignores routes around the ocean's edge",
        {"wrap_routes": False},
    ),
    Variant(
        "new_no_ride_drift",
        "ablation",
        "compact",
        FULL,
        10,
        "No timed pass through zones in oceans that cannot hold still",
        {"ride_drift": False},
    ),
    Variant(
        "new_entry_lead",
        "ablation",
        "compact",
        FULL,
        10,
        "First feeding guess 200 km ahead of the entry spot",
        {"entry_lead_km": 200.0},
    ),
    Variant(
        "new_predator_margin",
        "ablation",
        "compact",
        FULL,
        10,
        "Predator zone widened by 60 km",
        {"predator_extra_km": 60.0},
    ),
    # --- new layout with the breeding vector pointing somewhere else
    Variant(
        "new_breed_centre",
        "ablation",
        "compact",
        FULL,
        10,
        "Breeding vector points at the estimated centre, not the birthplace",
        {"zone_target": "centre"},
    ),
    Variant(
        "new_last_inside",
        "ablation",
        "compact",
        FULL,
        10,
        "Feeding and breeding vectors point at the last spot sensed inside",
        {"zone_target": "last_inside"},
    ),
)
BY_NAME = {variant.name: variant for variant in VARIANTS}

FIELDS = (
    "variant",
    "family",
    "description",
    "memory_bytes",
    "bytes_used",
    "seed",
    "days",
    "lifetime_years",
    "initial_jellyfish",
    "cap",
    "final_population",
    "peak_population",
    "survived",
    "births",
    "births_blocked_by_cap",
    "deaths_predator",
    "deaths_age",
    "eat_days",
    "max_generation",
    "extinct_day",
    "day_reached_10J",
    "day_reached_100J",
    "time_used_s",
    "error",
    "min_drift_km_per_day",
    "predator_feeding_overlap",
    "predator_breeding_overlap",
)


def min_drift(velocities: list[tuple[float, float]]) -> float:
    """Slowest net drift (km/day) any mix of the currents can achieve."""
    best = min(hypot(*v) for v in velocities)
    for a, b in itertools.combinations(velocities, 2):
        dx, dy = b[0] - a[0], b[1] - a[1]
        length = dx * dx + dy * dy
        if length:
            t = min(1.0, max(0.0, -(a[0] * dx + a[1] * dy) / length))
            best = min(best, hypot(a[0] + t * dx, a[1] + t * dy))
    for a, b, c in itertools.combinations(velocities, 3):
        d1 = a[0] * b[1] - a[1] * b[0]
        d2 = b[0] * c[1] - b[1] * c[0]
        d3 = c[0] * a[1] - c[1] * a[0]
        if (d1 >= 0 and d2 >= 0 and d3 >= 0) or (d1 <= 0 and d2 <= 0 and d3 <= 0):
            return 0.0
    return best


def run_one(job: tuple[str, int, int, float, int, int]) -> dict:
    name, seed, days, lifetime, initial, cap = job
    variant = BY_NAME[name]
    args = Args(
        gui=False,
        seed=seed,
        players=["6"],
        memory=variant.memory,
        lifetime_years=lifetime,
        initial_jellyfish=initial,
        days=days,
        max_population=cap,
        map=None,
        json_only=True,
    )
    engine = build_engine(args)
    group = engine.groups[0]
    player = group.player
    player.MODE = variant.mode
    for switch, value in variant.switches.items():
        if not hasattr(player.compact, switch):
            raise AttributeError(f"unknown switch {switch!r}")
        setattr(player.compact, switch, value)
    engine.run()

    ocean = engine.ocean
    stats = group.stats.to_dict()
    row = {
        "variant": variant.name,
        "family": variant.family,
        "description": variant.description,
        "memory_bytes": variant.memory,
        "bytes_used": variant.bytes_used,
        "seed": seed,
        "days": days,
        "lifetime_years": lifetime,
        "initial_jellyfish": initial,
        "cap": cap,
        "survived": int(stats["final_population"] > 0),
        "time_used_s": round(group.time_used, 3),
        "error": "" if group.error is None else group.error.strip().splitlines()[-1],
        "min_drift_km_per_day": round(
            min_drift([ocean.currents[d].velocity for d in Depth]), 2
        ),
        "predator_feeding_overlap": round(
            overlap_fraction(ocean.predator, ocean.feeding), 3
        ),
        "predator_breeding_overlap": round(
            overlap_fraction(ocean.predator, ocean.breeding), 3
        ),
    }
    for key in FIELDS:
        if key not in row:
            value = stats.get(key)
            row[key] = "" if value is None else value
    return row


def summarise(rows: list[dict], names: list[str]) -> list[dict]:
    full = {r["seed"]: r for r in rows if r["variant"] == "new_full"}
    summary = []
    for name in names:
        mine = [r for r in rows if r["variant"] == name]
        if not mine:
            continue
        finals = [r["final_population"] for r in mine]
        entry = {
            "variant": name,
            "family": mine[0]["family"],
            "description": mine[0]["description"],
            "memory_bytes": mine[0]["memory_bytes"],
            "bytes_used": mine[0]["bytes_used"],
            "seeds": len(mine),
            "survival_rate": round(statistics.mean(r["survived"] for r in mine), 3),
            "final_population_mean": round(statistics.mean(finals), 1),
            "final_population_median": statistics.median(finals),
            "final_population_stdev": round(statistics.pstdev(finals), 1),
            "peak_population_mean": round(
                statistics.mean(r["peak_population"] for r in mine), 1
            ),
            "births_mean": round(statistics.mean(r["births"] for r in mine), 1),
            "eat_days_mean": round(statistics.mean(r["eat_days"] for r in mine), 1),
            "deaths_predator_mean": round(
                statistics.mean(r["deaths_predator"] for r in mine), 1
            ),
            "time_used_s_mean": round(
                statistics.mean(r["time_used_s"] for r in mine), 2
            ),
            "errors": sum(bool(r["error"]) for r in mine),
        }
        if full:
            paired = [
                r["final_population"] - full[r["seed"]]["final_population"]
                for r in mine
                if r["seed"] in full
            ]
            entry["final_population_change_vs_new_full"] = round(
                statistics.mean(paired), 1
            )
            entry["seeds_worse_than_new_full"] = sum(d < 0 for d in paired)
            entry["seeds_better_than_new_full"] = sum(d > 0 for d in paired)
        summary.append(entry)
    return summary


def write_csv(path: Path, rows: list[dict], fields) -> None:
    with open(path, "w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(fields))
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--seeds", type=int, default=30, help="number of oceans")
    parser.add_argument("--first-seed", type=int, default=0)
    parser.add_argument("--days", type=int, default=1800)
    parser.add_argument("--lifetime", type=float, default=3.0)
    parser.add_argument("--initial", type=int, default=10)
    parser.add_argument("--cap", type=int, default=2000)
    parser.add_argument("--procs", type=int, default=max(1, (os.cpu_count() or 2) - 2))
    parser.add_argument("--only", nargs="+", choices=list(BY_NAME), default=None)
    parser.add_argument("--out", type=Path, default=RESULTS_DIRECTORY)
    ns = parser.parse_args()

    names = ns.only or [variant.name for variant in VARIANTS]
    seeds = range(ns.first_seed, ns.first_seed + ns.seeds)
    jobs = [
        (name, seed, ns.days, ns.lifetime, ns.initial, ns.cap)
        for name in names
        for seed in seeds
    ]
    # slowest variants first, so the pool stays busy to the end
    jobs.sort(key=lambda job: -BY_NAME[job[0]].memory)

    rows = []
    with ProcessPoolExecutor(max_workers=ns.procs) as pool:
        for done, row in enumerate(pool.map(run_one, jobs), 1):
            rows.append(row)
            if done % 20 == 0 or done == len(jobs):
                print(f"  {done}/{len(jobs)} runs finished", flush=True)
    rows.sort(key=lambda r: (names.index(r["variant"]), r["seed"]))

    ns.out.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    runs_path = ns.out / f"ablation_{stamp}.csv"
    summary_path = ns.out / f"ablation_{stamp}_summary.csv"
    summary = summarise(rows, names)
    write_csv(runs_path, rows, FIELDS)
    write_csv(summary_path, summary, summary[0].keys())

    print(
        f"\n{'variant':22s} {'bytes':>5s} {'alive':>6s} {'final':>7s} {'eat days':>9s}"
        f" {'pred deaths':>11s} {'vs full':>8s} {'time s':>7s}"
    )
    for entry in summary:
        print(
            f"{entry['variant']:22s} {entry['bytes_used']:5d}"
            f" {entry['survival_rate']:6.0%} {entry['final_population_mean']:7.1f}"
            f" {entry['eat_days_mean']:9.0f} {entry['deaths_predator_mean']:11.1f}"
            f" {entry.get('final_population_change_vs_new_full', 0):+8.1f}"
            f" {entry['time_used_s_mean']:7.2f}"
        )
    print(f"\nPer-run rows: {runs_path}\nSummary:      {summary_path}")


if __name__ == "__main__":
    main()
