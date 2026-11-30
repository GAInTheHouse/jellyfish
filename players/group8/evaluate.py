"""Compare players across many seeds and memory sizes.

uv run python -m players.group8.evaluate --players 8 r --memory 1 8 1024 --seeds 20

Eaten% and eat days are per jellyfish ever alive. A low population cap keeps
runs fast, but it also limits how far good strategies can pull apart.
"""

from __future__ import annotations

import argparse
import contextlib
import io
from concurrent.futures import ProcessPoolExecutor
from itertools import product
from statistics import mean, median
from time import perf_counter

from core.args import PLAYERS, Args
from core.runner import build_engine


def run_one(job: tuple) -> dict:
    player, memory, seed, days, initial, lifetime, cap = job
    args = Args(
        False,
        seed,
        [player],
        memory,
        lifetime,
        initial,
        days,
        cap,
        None,
        True,
    )
    engine = build_engine(args)
    start = perf_counter()
    quiet = io.StringIO()
    with contextlib.redirect_stdout(quiet), contextlib.redirect_stderr(quiet):
        engine.run()
    group = engine.groups[0]
    stats = group.stats.to_dict()
    born = initial + stats["births"]
    return {
        "player": player,
        "memory": memory,
        "seed": seed,
        "crashed": group.error is not None,
        "alive": stats["final_population"] > 0,
        "final": stats["final_population"],
        "births": stats["births"],
        "eaten_pct": 100 * stats["deaths_predator"] / born,
        "eat_per_jelly": stats["eat_days"] / born,
        "seconds": perf_counter() - start,
    }


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--players", nargs="+", default=["8"], choices=list(PLAYERS))
    p.add_argument("--memory", nargs="+", type=int, default=[1, 8, 16, 1024])
    p.add_argument("--seeds", type=int, default=20, help="number of seeds")
    p.add_argument("--first-seed", type=int, default=1)
    p.add_argument("-T", "--days", type=int, default=1800)
    p.add_argument("-J", "--initial", type=int, default=20)
    p.add_argument("-S", "--lifetime", type=float, default=3.0)
    p.add_argument("--max-population", type=int, default=500)
    p.add_argument("--per-seed", action="store_true")
    a = p.parse_args()

    seeds = range(a.first_seed, a.first_seed + a.seeds)
    jobs = [
        (pl, m, s, a.days, a.initial, a.lifetime, a.max_population)
        for pl, m, s in product(a.players, a.memory, seeds)
    ]
    with ProcessPoolExecutor() as pool:
        rows = list(pool.map(run_one, jobs))

    print(
        f"{a.seeds} seeds, T={a.days}, J={a.initial}, S={a.lifetime}, "
        f"cap={a.max_population}"
    )
    print(
        "player  bytes crashed survived  mean_final  med_final  mean_births"
        "  eaten%  eat_days/jelly  sec/run"
    )
    for pl, m in product(a.players, a.memory):
        r = [x for x in rows if x["player"] == pl and x["memory"] == m]
        print(
            f"{pl:>6} {m:>6} {sum(x['crashed'] for x in r):>7} "
            f"{sum(x['alive'] for x in r):>5}/{len(r):<3}"
            f"{mean(x['final'] for x in r):>10.1f} "
            f"{median(x['final'] for x in r):>10.1f} "
            f"{mean(x['births'] for x in r):>12.1f} "
            f"{mean(x['eaten_pct'] for x in r):>7.1f} "
            f"{mean(x['eat_per_jelly'] for x in r):>15.1f} "
            f"{mean(x['seconds'] for x in r):>8.1f}"
        )
    if a.per_seed:
        for x in rows:
            print(x)


if __name__ == "__main__":
    main()
