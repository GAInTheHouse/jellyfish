"""Where do Player 6's jellyfish still fail? Per-run failure breakdown.

For each (memory, seed) run of group 6 alone, records:
  - predator deaths by season, split into "in its seasonal target zone" vs
    "travelling / searching"
  - summer: share of jellyfish-days in the feeding zone; share of mature
    jellyfish that end summer with no capacity (fed < 10 days)
  - winter: share of days in the breeding zone; capacity left unused at the
    end of winter (offspring it was allowed but never had)
  - the ocean's layout: predator overlapping a zone, predator on the
    straight route between feeding and breeding, currents unable to hold
    still (all within a half-plane)

Usage: uv run python -m players.group6.diagnose --memory 1 4 8 64 --seeds 40
Writes players/group6/results/diagnose.jsonl and prints a summary.
"""

from __future__ import annotations

import argparse
import json
import statistics
from concurrent.futures import ProcessPoolExecutor
from math import atan2, degrees, hypot
from pathlib import Path

from core.args import Args
from core.depth import Depth
from core.runner import build_engine
from core.seasons import Season, season_of

RESULTS = Path(__file__).resolve().parent / "results"
SEASONS = [s.name for s in Season]


def _d(a: float, b: float) -> float:
    d = abs(a - b) % 1000
    return min(d, 1000 - d)


def _inside(x, y, z) -> bool:
    return _d(x, z.x) ** 2 + _d(y, z.y) ** 2 <= z.radius**2


def _layout(ocean) -> dict:
    f, b, p = ocean.feeding, ocean.breeding, ocean.predator
    # shortest torus vector feeding -> breeding, then distance of the
    # predator centre from that segment
    dx = (b.x - f.x + 500) % 1000 - 500
    dy = (b.y - f.y + 500) % 1000 - 500
    px = (p.x - f.x + 500) % 1000 - 500
    py = (p.y - f.y + 500) % 1000 - 500
    length2 = dx * dx + dy * dy
    t = max(0.0, min(1.0, (px * dx + py * dy) / length2)) if length2 else 0.0
    gap = hypot(px - t * dx, py - t * dy)
    headings = sorted(ocean.currents[d].heading % 360 for d in Depth)
    widest = max((headings[(i + 1) % 4] - headings[i]) % 360 for i in range(4))
    return {
        "pred_on_route": gap < p.radius,
        "pred_overlaps_feed": hypot(_d(p.x, f.x), _d(p.y, f.y)) < 2 * p.radius,
        "pred_overlaps_breed": hypot(_d(p.x, b.x), _d(p.y, b.y)) < 2 * p.radius,
        "route_km": round(length2**0.5),
        "cannot_hold": widest > 180,  # all currents in a half-plane
        "angle": round(degrees(atan2(dy, dx))),
    }


def run(job) -> dict:
    memory, seed, days, lifetime, initial, cap = job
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
    g = engine.groups[0]
    o = engine.ocean
    deaths = {f"{s}_{w}": 0 for s in SEASONS for w in ("target", "travel")}
    zone_days = {"summer": 0, "summer_feed": 0, "winter": 0, "winter_breed": 0}
    pred_days = {s: 0 for s in SEASONS}
    all_days = {s: 0 for s in SEASONS}
    cap_stats = {"mature_fall": 0, "no_capacity": 0, "cap_total": 0, "cap_unused": 0}

    original_kill = engine._kill

    def kill(group, j, cause):
        if cause == "predator":
            s = season_of(engine.day_of_year)
            zone = o.feeding if s in (Season.SPRING, Season.SUMMER) else o.breeding
            where = "target" if _inside(j.x, j.y, zone) else "travel"
            deaths[f"{s.name}_{where}"] += 1
        original_kill(group, j, cause)

    engine._kill = kill
    while not engine.finished and g.alive:
        doy = engine.day_of_year
        s = season_of(doy)
        for j in g.alive:
            all_days[s.name] += 1
            pred_days[s.name] += _inside(j.x, j.y, o.predator)
            if s == Season.SUMMER:
                zone_days["summer"] += 1
                zone_days["summer_feed"] += _inside(j.x, j.y, o.feeding)
            elif s == Season.WINTER:
                zone_days["winter"] += 1
                zone_days["winter_breed"] += _inside(j.x, j.y, o.breeding)
        if doy == 182:  # capacity was just set on day 181
            for j in g.alive:
                if j.is_mature:
                    cap_stats["mature_fall"] += 1
                    cap_stats["no_capacity"] += j.capacity == 0
                    cap_stats["cap_total"] += j.capacity
        if doy == 360:  # last day of winter: what was never used
            cap_stats["cap_unused"] += sum(j.capacity for j in g.alive)
        engine.step()
    stats = g.stats.to_dict()
    return {
        "memory": memory,
        "seed": seed,
        "final": stats["final_population"],
        "births": stats["births"],
        "eaten": stats["deaths_predator"],
        "extinct_day": stats["extinct_day"],
        "deaths": deaths,
        "zone_days": zone_days,
        "pred_days": pred_days,
        "all_days": all_days,
        "capacity": cap_stats,
        "layout": _layout(o),
    }


def pct(a, b) -> str:
    return f"{100 * a / b:5.1f}%" if b else "   - "


def summarise(rows) -> None:
    by_mem = {}
    for r in rows:
        by_mem.setdefault(r["memory"], []).append(r)
    for mem, rs in sorted(by_mem.items()):
        n = len(rs)
        print(f"\n=== {mem} bytes, {n} seeds ===")
        print(
            f"mean final {statistics.mean(r['final'] for r in rs):.0f}, "
            f"extinct {sum(r['final'] == 0 for r in rs)}/{n}, "
            f"mean eaten {statistics.mean(r['eaten'] for r in rs):.0f}"
        )

        def tot(key, sub, rs=rs):
            return sum(r[key][sub] for r in rs)

        eaten = sum(r["eaten"] for r in rs) or 1
        print("predator deaths by season (in target zone / travelling):")
        for s in SEASONS:
            t, v = tot("deaths", f"{s}_target"), tot("deaths", f"{s}_travel")
            print(
                f"  {s:<7} target {pct(t, eaten)}  travel {pct(v, eaten)}"
                f"   days in predator zone {pct(tot('pred_days', s), tot('all_days', s))}"
            )
        print(
            f"summer days in feeding zone   {pct(tot('zone_days', 'summer_feed'), tot('zone_days', 'summer'))}"
        )
        print(
            f"winter days in breeding zone  {pct(tot('zone_days', 'winter_breed'), tot('zone_days', 'winter'))}"
        )
        print(
            f"mature adults with 0 capacity {pct(tot('capacity', 'no_capacity'), tot('capacity', 'mature_fall'))}"
        )
        print(
            f"capacity never used           {pct(tot('capacity', 'cap_unused'), tot('capacity', 'cap_total'))}"
        )
        for flag in (
            "pred_on_route",
            "pred_overlaps_feed",
            "pred_overlaps_breed",
            "cannot_hold",
        ):
            yes = [r for r in rs if r["layout"][flag]]
            no = [r for r in rs if not r["layout"][flag]]
            if yes and no:
                print(
                    f"  {flag:<20} yes: {len(yes):2d} oceans, mean final "
                    f"{statistics.mean(r['final'] for r in yes):5.0f}, extinct "
                    f"{sum(r['final'] == 0 for r in yes):2d} | no: {len(no):2d} oceans, "
                    f"mean final {statistics.mean(r['final'] for r in no):5.0f}, "
                    f"extinct {sum(r['final'] == 0 for r in no):2d}"
                )


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--memory", nargs="+", type=int, default=[1, 4, 8, 64])
    ap.add_argument("--seeds", type=int, default=40)
    ap.add_argument("--first-seed", type=int, default=60001)
    ap.add_argument("--cap", type=int, default=500)
    ap.add_argument("--workers", type=int, default=None)
    a = ap.parse_args()
    RESULTS.mkdir(exist_ok=True)
    jobs = [
        (m, s, 1800, 205.0, 20, a.cap)
        for m in a.memory
        for s in range(a.first_seed, a.first_seed + a.seeds)
    ]
    with ProcessPoolExecutor(a.workers) as pool:
        rows = list(pool.map(run, jobs))
    with open(RESULTS / "diagnose.jsonl", "w") as f:
        f.writelines(json.dumps(r) + "\n" for r in rows)
    summarise(rows)


if __name__ == "__main__":
    main()
