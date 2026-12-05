"""Compare Player6 modes over many seeds and memory sizes (runs in parallel).

Usage: uv run python -m players.group6.sweep --modes adaptive compact legacy \
           --memory 1 2 4 8 16 64 1024 --seeds 20
Prints, per mode and memory size: median final population, extinct runs,
mean births / predator deaths. Uses the canonical defaults otherwise.
"""

from __future__ import annotations

import argparse
import json
import statistics
import subprocess
import sys
from concurrent.futures import ProcessPoolExecutor

RUNNER = (
    "import sys, runpy; sys.path.insert(0, '.');"
    "import players.group6.player as p; p.Player6.MODE = sys.argv[1];"
    "sys.argv = ['main.py'] + sys.argv[2:];"
    "runpy.run_path('main.py', run_name='__main__')"
)


def run(job):
    mode, memory, seed, days, lifetime, initial = job
    out = subprocess.run(
        [
            sys.executable,
            "-c",
            RUNNER,
            mode,
            "--players",
            "6",
            "--seed",
            str(seed),
            "-T",
            str(days),
            "-M",
            str(memory),
            "-S",
            str(lifetime),
            "-J",
            str(initial),
            "--json",
        ],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    g = json.loads(out)["groups"]["Group 6"]
    return mode, memory, seed, g


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--modes", nargs="+", default=["adaptive", "compact", "legacy"])
    ap.add_argument("--memory", nargs="+", type=int, default=[64])
    ap.add_argument("--seeds", type=int, default=20)
    ap.add_argument("--first-seed", type=int, default=1)
    ap.add_argument("--days", type=int, default=1800)
    ap.add_argument("--lifetime", type=float, default=205)
    ap.add_argument("--initial", type=int, default=20)
    a = ap.parse_args()
    seeds = range(a.first_seed, a.first_seed + a.seeds)
    jobs = [
        (m, mem, s, a.days, a.lifetime, a.initial)
        for mem in a.memory
        for m in a.modes
        for s in seeds
    ]
    rows = {}
    with ProcessPoolExecutor() as pool:
        for mode, mem, seed, g in pool.map(run, jobs):
            rows.setdefault((mem, mode), []).append(g)
    print(
        f"{a.seeds} seeds from {a.first_seed}, {a.days} days, S={a.lifetime} years, "
        f"J={a.initial}"
    )
    print(
        f"{'bytes':>5} {'mode':<9} {'median':>7} {'mean':>8} {'extinct':>7} "
        f"{'births':>8} {'eaten':>8}"
    )
    for (mem, mode), gs in sorted(rows.items()):
        finals = [g["final_population"] for g in gs]
        print(
            f"{mem:>5} {mode:<9} {statistics.median(finals):>7.0f} "
            f"{statistics.mean(finals):>8.0f} {sum(f == 0 for f in finals):>7} "
            f"{statistics.mean(g['births'] for g in gs):>8.0f} "
            f"{statistics.mean(g['deaths_predator'] for g in gs):>8.0f}"
        )


if __name__ == "__main__":
    main()
