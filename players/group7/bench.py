"""Benchmark groups on the same oceans, one process per (group, config).

Each group runs alone (the ocean depends only on the seed, so every group
sees the same zones and currents), which parallelises well and keeps one
slow player from holding up the rest.

    uv run python players/group7/bench.py --groups 1 4 5 7 8 9 10 \
        --memory 1 8 64 1024 --seeds 1-5 --setting short long --out bench.csv
"""

from __future__ import annotations

import argparse
import csv
import itertools
import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SETTINGS = {
    "short": {"J": 10, "S": 3, "T": 1080},  # simulator defaults
    "long": {"J": 20, "S": 205, "T": 1800},  # day-2 class run
}
FIELDS = [
    "group", "setting", "memory", "seed", "map", "final_population", "births",
    "deaths_predator", "deaths_age", "day_reached_10J", "day_reached_100J",
    "extinct_day", "time_used_s", "error",
]  # fmt: skip


def parse_seeds(text: str) -> list[int]:
    if "-" in text:
        lo, hi = text.split("-")
        return list(range(int(lo), int(hi) + 1))
    return [int(s) for s in text.split(",")]


def run(group, setting, memory, seed, map_path, cap, timeout, root):
    p = SETTINGS[setting]
    cmd = [sys.executable, "main.py", "--json", "--players", group]
    cmd += ["--seed", str(seed), "-T", str(p["T"]), "-M", str(memory)]
    cmd += ["-S", str(p["S"]), "-J", str(p["J"]), "--max_population", str(cap)]
    if map_path:
        cmd += ["--map_path", map_path]
    row = {
        "group": group,
        "setting": setting,
        "memory": memory,
        "seed": seed,
        "map": map_path or "",
    }
    try:
        out = subprocess.run(
            cmd, cwd=root, capture_output=True, text=True, timeout=timeout, check=False
        )
        g = next(iter(json.loads(out.stdout)["groups"].values()))
        row.update({k: g.get(k) for k in FIELDS if k in g})
        if g.get("error"):
            row["error"] = "crash"
    except subprocess.TimeoutExpired:
        row["error"] = "timeout"
    except Exception as e:  # noqa: BLE001
        row["error"] = repr(e)[:80]
    return row


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--groups", nargs="+", default=[str(i) for i in range(1, 11)])
    ap.add_argument("--memory", nargs="+", type=int, default=[8])
    ap.add_argument("--seeds", default="1-5")
    ap.add_argument("--maps", nargs="*", default=[""])
    ap.add_argument("--setting", nargs="+", default=["short"])
    ap.add_argument("--cap", type=int, default=10000)
    ap.add_argument("--workers", type=int, default=14)
    ap.add_argument("--timeout", type=int, default=900)
    ap.add_argument("--root", default=str(ROOT), help="repo to run main.py in")
    ap.add_argument("--out", default="bench.csv")
    a = ap.parse_args()
    maps = [m if m not in ("", "none") else None for m in a.maps]
    jobs = list(
        itertools.product(a.groups, a.setting, a.memory, parse_seeds(a.seeds), maps)
    )
    out = Path(a.out)
    with out.open("w", newline="") as f, ThreadPoolExecutor(a.workers) as ex:
        w = csv.DictWriter(f, FIELDS)
        w.writeheader()
        futs = [ex.submit(run, *j, a.cap, a.timeout, a.root) for j in jobs]
        for i, fut in enumerate(as_completed(futs), 1):
            w.writerow(fut.result())
            f.flush()
            if i % 20 == 0:
                print(f"{i}/{len(jobs)}", flush=True)


if __name__ == "__main__":
    main()
