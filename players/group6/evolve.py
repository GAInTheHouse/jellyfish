"""Offline evolution of Player 6's tuning constants, one memory size at a time.

A genetic algorithm over the constants in PARAMS: each genome is scored on
the same training seeds under every config in CONFIGS (fitness = mean of
log(1 + final population)), the best third survive, and children are made by
uniform crossover plus Gaussian mutation. The winner is then checked against
the defaults (and Lucy's compact / old legacy modes) on separate seeds.

Usage (repository root):
    uv run python -m players.group6.evolve --memory 1 2 4 8 64 \
        --pop 20 --gens 25 --train 12 --valid 40
Writes players/group6/results/evolve_<memory>.json and appends progress to
players/group6/results/evolve.log.
"""

from __future__ import annotations

import argparse
import json
import math
import random
import statistics
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from core.args import Args
from core.runner import build_engine

RESULTS = Path(__file__).resolve().parent / "results"

# (days, lifetime years, initial jellyfish): the canonical test and the
# simulator defaults (10 years, 3-year lifetime).
CONFIGS = ((1800, 205.0, 20), (3600, 3.0, 10))

# name, default, low, high, integer
PARAMS = (
    ("predator_penalty_days", 8.0, 0.0, 40.0, False),
    ("predator_penalty_km", 300.0, 0.0, 1500.0, False),
    ("predator_margin_km", 40.0, 0.0, 150.0, False),
    ("predator_extra_km", 0.0, 0.0, 100.0, False),
    ("grid_penalty", 1.5, 0.0, 5.0, False),
    ("ride_tolerance_km", 50.0, 10.0, 150.0, False),
    ("pass_day_feed", 135.5, 95.0, 175.0, False),
    ("pass_day_breed", 305.0, 275.0, 350.0, False),
    ("explore_scale", 1.0, 0.25, 4.0, False),
    ("hint_explore_chance", 0.03, 0.0, 0.3, False),
    ("gene_mutation_chance", 0.25, 0.0, 0.6, False),
    ("hold_radius_km", 60.0, 10.0, 150.0, False),
    ("min_progress", 0.3, 0.0, 0.9, False),
    ("breed_spare_days", 5, 0, 20, True),
)
DEFAULT = {name: default for name, default, *_ in PARAMS}


def apply(player, genome: dict) -> None:
    brain = player.adaptive
    for name, value in genome.items():
        if name == "pass_day_feed":
            brain.pass_day = (value, brain.pass_day[1])
        elif name == "pass_day_breed":
            brain.pass_day = (brain.pass_day[0], value)
        elif name == "breed_spare_days":
            player.BREED_SPARE_DAYS = int(value)
        else:
            setattr(brain, name, value)


def run_one(job) -> dict:
    mode, genome, memory, seed, (days, lifetime, initial), cap = job
    from players.group6.player import Player6

    # An explicit genome is applied on top of the plain defaults; None means
    # "the player as shipped" (with its evolved table).
    Player6.USE_EVOLVED = genome is None
    engine = build_engine(
        Args(
            gui=False,
            seed=seed,
            players=["6"],
            memory=memory,
            lifetime_years=lifetime,
            initial_jellyfish=initial,
            days=days,
            max_population=cap,
            map=None,
            json_only=True,
        )
    )
    player = engine.groups[0].player
    player.MODE = mode
    if genome:
        apply(player, genome)
    engine.run()
    stats = engine.groups[0].stats.to_dict()
    return {
        "final": stats["final_population"],
        "births": stats["births"],
        "eaten": stats["deaths_predator"],
        "speed": 1 - stats["day_reached_100J"] / days
        if stats["day_reached_100J"] is not None
        else 0.0,
    }


def score(results: list[dict]) -> float:
    """Survival and size (log of final population) plus growth speed (0-1,
    how early it reached 100 jellyfish), so capped runs still differ."""
    return statistics.mean(math.log1p(r["final"]) + r["speed"] for r in results)


def jobs_for(mode, genome, memory, seeds, cap):
    return [(mode, genome, memory, s, cfg, cap) for cfg in CONFIGS for s in seeds]


def mutate(genome: dict, rng: random.Random, strength: float) -> dict:
    child = dict(genome)
    for name, _, low, high, integer in PARAMS:
        if rng.random() < 0.4:
            value = child[name] + rng.gauss(0, strength * (high - low))
            value = min(high, max(low, value))
            child[name] = round(value) if integer else value
    return child


def crossover(a: dict, b: dict, rng: random.Random) -> dict:
    return {name: (a if rng.random() < 0.5 else b)[name] for name in a}


def log(line: str) -> None:
    print(line, flush=True)
    with open(RESULTS / "evolve.log", "a") as f:
        f.write(line + "\n")


def evolve(memory: int, a, pool) -> dict:
    rng = random.Random(1000 + memory)
    train = list(range(1, a.train + 1))
    valid = list(range(10_001, 10_001 + a.valid))
    population = [dict(DEFAULT)] + [mutate(DEFAULT, rng, 0.3) for _ in range(a.pop - 1)]
    history, best = [], (float("-inf"), DEFAULT)
    for gen in range(a.gens):
        start = time.time()
        batches = [jobs_for("adaptive", g, memory, train, a.cap) for g in population]
        flat = [job for batch in batches for job in batch]
        results = list(pool.map(run_one, flat, chunksize=1))
        scored, k = [], 0
        for genome, batch in zip(population, batches):
            scored.append((score(results[k : k + len(batch)]), genome))
            k += len(batch)
        scored.sort(key=lambda x: -x[0])
        if scored[0][0] > best[0]:
            best = scored[0]
        history.append([s for s, _ in scored])
        log(
            f"M={memory} gen {gen + 1}/{a.gens}: best {scored[0][0]:.3f} "
            f"median {statistics.median(s for s, _ in scored):.3f} "
            f"overall best {best[0]:.3f} ({time.time() - start:.0f}s)"
        )
        elite = [g for _, g in scored[: max(2, a.pop // 3)]]
        strength = 0.15 * (1 - gen / a.gens) + 0.03
        population = elite[:]
        while len(population) < a.pop:
            p1, p2 = rng.sample(elite, 2)
            population.append(mutate(crossover(p1, p2, rng), rng, strength))

    # Check the winner on unseen seeds against the defaults and other modes.
    checks = {
        "evolved": ("adaptive", best[1]),
        "adaptive_default": ("adaptive", None),
        "compact": ("compact", None),
        "legacy": ("legacy", None),
    }
    validation = {}
    for label, (mode, genome) in checks.items():
        res = list(
            pool.map(run_one, jobs_for(mode, genome, memory, valid, a.valid_cap))
        )
        per_cfg = {}
        for i, cfg in enumerate(CONFIGS):
            part = res[i * len(valid) : (i + 1) * len(valid)]
            finals = [r["final"] for r in part]
            per_cfg[f"T{cfg[0]}_S{cfg[1]:g}_J{cfg[2]}"] = {
                "median_final": statistics.median(finals),
                "mean_final": statistics.mean(finals),
                "extinct": sum(f == 0 for f in finals),
                "mean_births": statistics.mean(r["births"] for r in part),
                "mean_eaten": statistics.mean(r["eaten"] for r in part),
            }
        validation[label] = {"score": score(res), "configs": per_cfg}
        log(f"M={memory} validation {label}: score {score(res):.3f} {per_cfg}")
    out = {
        "memory": memory,
        "best_genome": best[1],
        "train_score": best[0],
        "validation": validation,
        "history": history,
        "settings": vars(a),
    }
    (RESULTS / f"evolve_{memory}.json").write_text(json.dumps(out, indent=1))
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--memory", nargs="+", type=int, default=[1, 2, 4, 8, 64])
    ap.add_argument("--pop", type=int, default=20)
    ap.add_argument("--gens", type=int, default=25)
    ap.add_argument("--train", type=int, default=12)
    ap.add_argument("--valid", type=int, default=40)
    ap.add_argument("--workers", type=int, default=None)
    ap.add_argument("--cap", type=int, default=500)
    ap.add_argument("--valid-cap", type=int, default=1000)
    a = ap.parse_args()
    RESULTS.mkdir(exist_ok=True)
    with ProcessPoolExecutor(max_workers=a.workers) as pool:
        for memory in a.memory:
            evolve(memory, a, pool)


if __name__ == "__main__":
    main()
