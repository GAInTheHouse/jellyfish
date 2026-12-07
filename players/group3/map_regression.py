"""Score group 3 on the fixed maps at each memory size.

Usage (from the repository root):
    uv run python players/group3/map_regression.py --candidates shipped
    uv run python players/group3/map_regression.py --memories 1 --seeds 1

Every memory size, map, and seed is one job in a single process pool, so the
six memory modes run together instead of one size after another. Workers
default to the machine's CPU count. Longer memories are queued first so a
short job can fill a worker that finishes early.

The grid is the maps under maps/group1, maps/group3, maps/group5,
maps/group7, and maps/template, plus maps/slow_lane.json. Seeds 1..5,
memory sizes 1, 2, 4, 8, 16, and 1024. J=10, lifetime 3 years, 3600 days.
A candidate is the shipped player, Pace, Atlas, or (below 4 bytes) Chart.
Results land in players/group3/results/maps_<timestamp>.csv.
"""

from __future__ import annotations

import sys
from pathlib import Path

# `python players/group3/map_regression.py` puts this directory on sys.path,
# not the repository root. The simulator imports need the root.
_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

import argparse
import csv
import os
import random
import statistics
import time
import traceback
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import datetime

from core.args import MapArgs
from core.engine import Engine, Group, SimConfig
from core.ocean import Ocean
from core.runner import spawn_points
from core.stats import GroupStats
from players.group3.player import Player3

RESULTS = Path(__file__).resolve().parent / "results"
MAP_FOLDERS = (
    "maps/group1",
    "maps/group3",
    "maps/group5",
    "maps/group7",
    "maps/template",
)
MEMORIES = (1, 2, 4, 8, 16, 1024)
SEEDS = (1, 2, 3, 4, 5)
FIELDS = (
    "map",
    "candidate",
    "policy",
    "memory_bytes",
    "seed",
    "final_population",
    "births",
    "deaths_predator",
    "extinct_day",
    "day_reached_10J",
    "error",
)


def map_paths() -> list[Path]:
    """Every shared layout the regression scores, in a stable order."""
    found: list[Path] = []
    for folder in MAP_FOLDERS:
        found.extend(sorted((_ROOT / folder).glob("*.json")))
    slow = _ROOT / "maps" / "slow_lane.json"
    if slow.is_file():
        found.append(slow)
    return found


def candidates_for(memory: int) -> list[str]:
    """Shipped player, Pace, Atlas, and the 1-byte Chart probe.

    At 4 bytes and up, Chart is the shipped commute, so it is not a second job.
    """
    names = ["shipped", "pace", "atlas"]
    if memory < 4:
        names.append("chart")
    return names


def _run_one(job: tuple) -> dict:
    map_path, candidate, memory, seed = job
    label = Path(map_path).relative_to(_ROOT).as_posix()
    try:
        layout = MapArgs.read(Path(map_path))
        rng = random.Random(seed)
        ocean = Ocean.generate(
            rng,
            feeding=layout.feeding,
            breeding=layout.breeding,
            predator=layout.predator,
            headings=layout.headings or None,
        )
        starts = spawn_points(rng, ocean, 10)
        config = SimConfig(
            memory_size=memory,
            lifetime_days=3 * 360,
            initial_jellyfish=10,
            days=3600,
            max_population=2000,
        )
        policy = None if candidate == "shipped" else candidate
        player = Player3(
            memory, config.lifetime_days, random.Random(seed), tiny_policy=policy
        )
        group = Group(
            0,
            "3",
            "Group 3",
            player,
            random.Random(seed),
            GroupStats(initial=10),
        )
        engine = Engine(ocean, [group], config, starts)
        engine.run()
        stats = group.stats.to_dict()
        return {
            "map": label,
            "candidate": candidate,
            "policy": player.tiny_policy,
            "memory_bytes": memory,
            "seed": seed,
            "final_population": stats["final_population"],
            "births": stats["births"],
            "deaths_predator": stats["deaths_predator"],
            "extinct_day": stats["extinct_day"],
            "day_reached_10J": stats["day_reached_10J"],
            "error": group.error,
        }
    except Exception:  # noqa: BLE001 - one bad job must not hide the rest
        return {
            "map": label,
            "candidate": candidate,
            "policy": candidate,
            "memory_bytes": memory,
            "seed": seed,
            "final_population": 0,
            "births": 0,
            "deaths_predator": 0,
            "extinct_day": 0,
            "day_reached_10J": None,
            "error": traceback.format_exc(),
        }


def _alive(row: dict) -> bool:
    return (
        row["error"] is None
        and row["extinct_day"] in (None, "")
        and (row["final_population"] or 0) > 0
    )


def _median(values: list[float]) -> float:
    return statistics.median(values) if values else 0.0


def _key(rows: list[dict]) -> tuple:
    survived = _median([1.0 if _alive(row) else 0.0 for row in rows])
    births = _median([row["births"] or 0 for row in rows])
    eaten = _median([row["deaths_predator"] or 0 for row in rows])
    reached = [row["day_reached_10J"] for row in rows if row["day_reached_10J"]]
    day10 = statistics.median(reached) if reached else 1e9
    return (survived, births, -eaten, -day10)


def _misses(rows: list[dict]) -> int:
    return sum(not _alive(row) for row in rows)


def summarize(rows: list[dict]) -> None:
    print(f"rows {len(rows)}  crashes {sum(row['error'] is not None for row in rows)}")
    maps = sorted({row["map"] for row in rows})
    for memory in sorted({row["memory_bytes"] for row in rows}):
        print(f"\n{memory} bytes")
        groups: dict[str, list[dict]] = {}
        for row in rows:
            if row["memory_bytes"] != memory:
                continue
            groups.setdefault(row["candidate"], []).append(row)
        header = "  " + f"{'map':<42}" + "".join(f"{name:>10}" for name in groups)
        print(header)
        for name in maps:
            cells = []
            for sample in groups.values():
                here = [row for row in sample if row["map"] == name]
                alive = sum(_alive(row) for row in here)
                cells.append(f"{alive}/{len(here)}" if here else "-")
            print(f"  {name:<42}" + "".join(f"{cell:>10}" for cell in cells))
        # Fewer extinctions first, then the bake-off sort (higher key is better).
        ranked = sorted(
            groups,
            key=lambda name: (
                _misses(groups[name]),
                tuple(-part for part in _key(groups[name])),
            ),
        )
        winner = ranked[0]
        covered = _misses(groups[winner]) == 0
        print(
            f"  winner {winner} ({groups[winner][0]['policy']})"
            + (
                " covers every map and seed"
                if covered
                else f" misses {_misses(groups[winner])}"
            )
        )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--memories", nargs="+", type=int, default=list(MEMORIES))
    parser.add_argument("--seeds", nargs="+", type=int, default=list(SEEDS))
    parser.add_argument("--candidates", nargs="+", default=None)
    parser.add_argument(
        "--workers",
        type=int,
        default=os.cpu_count() or 4,
        help="process pool size (default: CPU count)",
    )
    args = parser.parse_args()
    paths = map_paths()
    jobs = []
    for memory in args.memories:
        names = args.candidates or candidates_for(memory)
        for candidate in names:
            for path in paths:
                for seed in args.seeds:
                    jobs.append((str(path), candidate, memory, seed))
    # Longest memories first. A 1024-byte commute that lives the full 3600
    # days should already be running while a 1-byte sweep finishes.
    jobs.sort(key=lambda job: (-job[2], job[0], job[1], job[3]))
    print(
        f"jobs {len(jobs)}  workers {args.workers}  "
        f"memories {sorted(set(args.memories))}",
        flush=True,
    )
    rows: list[dict] = []
    started = time.monotonic()
    done_count = 0
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        futures = [pool.submit(_run_one, job) for job in jobs]
        for done in as_completed(futures):
            row = done.result()
            rows.append(row)
            done_count += 1
            print(
                f"[{done_count}/{len(jobs)}] {row['map']} {row['candidate']} "
                f"M{row['memory_bytes']} seed {row['seed']} "
                f"births {row['births']} final {row['final_population']} "
                f"extinct {row['extinct_day']}",
                flush=True,
            )
    print(f"elapsed {time.monotonic() - started:.0f}s", flush=True)
    RESULTS.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    path = RESULTS / f"maps_{stamp}.csv"
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(FIELDS))
        writer.writeheader()
        writer.writerows(rows)
    print(path)
    summarize(rows)


if __name__ == "__main__":
    main()
