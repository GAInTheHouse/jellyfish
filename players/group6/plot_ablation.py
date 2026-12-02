# /// script
# requires-python = ">=3.12"
# dependencies = ["matplotlib>=3.8"]
# ///
"""Plot the per-run CSV written by players/group6/ablate.py.

matplotlib is not in the project env, so this carries its own dependency via
the PEP 723 header above. Run it with uv, which reads that header and builds a
throwaway env:

    uv run players/group6/plot_ablation.py                  # newest ablation CSV
    uv run players/group6/plot_ablation.py --csv players/group6/results/ablation_X.csv

Writes three figures next to the CSV, one per metric: final population, peak
population and days survived. Each has two stacked panels:
  top     old vs new memory layout, by memory given (-M), log scale
  bottom  the new layout with one piece removed at a time
Each bar is the mean over all oceans (seeds), labelled with its value.
Higher is better throughout.
"""

from __future__ import annotations

import argparse
import csv
import statistics
import textwrap
from collections import defaultdict
from pathlib import Path

import matplotlib.pyplot as plt

plt.rcParams.update(
    {
        "font.family": "serif",
        "font.serif": ["STIXGeneral", "Times New Roman", "DejaVu Serif"],
        "mathtext.fontset": "stix",
        "axes.titlesize": 13,
        "axes.labelsize": 12,
        "xtick.labelsize": 11,
        "ytick.labelsize": 11,
        "legend.fontsize": 11,
        "xtick.direction": "out",
        "ytick.direction": "out",
    }
)

RESULTS_DIRECTORY = Path(__file__).resolve().parent / "results"

# Distinct, colour-blind-friendly hues (same palette as the socks plots).
LAYOUT_COLORS = {"old": "#1b1b3a", "new": "#c0392b"}
LAYOUT_LABELS = {
    "old": "old layout",
    "new": "new layout",
}
ABLATION_LABELS = {
    "new_full": "full new layout",
    "new_no_predator_map": "no predator vector",
    "new_no_remainder": "no carried remainder",
    "new_no_refine": "no zone correction",
    "new_no_wrap_routes": "no wrap-around routes",
    "new_no_ride_drift": "no timed drift pass",
    "new_entry_lead": "with entry lead",
    "new_predator_margin": "with wider predator margin",
    "new_breed_centre": "breed at centre guess",
    "new_last_inside": "last spot inside",
}
METRICS = (
    ("final_population", "final population", "Final Population"),
    ("peak_population", "peak population", "Peak Population"),
    ("days_survived", "days survived", "Days Survived"),
)


def load(path: Path) -> dict[str, list[dict]]:
    """CSV -> {variant: [row, ...]} with numbers parsed and days_survived added."""
    by_variant: dict[str, list[dict]] = defaultdict(list)
    with open(path, newline="") as handle:
        for row in csv.DictReader(handle):
            for key in ("memory_bytes", "final_population", "peak_population", "days"):
                row[key] = int(row[key])
            extinct = row["extinct_day"]
            row["days_survived"] = int(extinct) if extinct else row["days"]
            by_variant[row["variant"]].append(row)
    return by_variant


def mean_of(rows: list[dict], key: str) -> float:
    return statistics.mean(row[key] for row in rows)


def _bars(ax, labels, values, colors, limit) -> None:
    positions = range(len(values))
    ax.bar(positions, values, color=colors, width=0.62, zorder=2)
    for position, value in zip(positions, values):
        if value > 0.15 * limit:  # label inside the bar, clear of the limit line
            ax.text(
                position,
                value - 0.03 * limit,
                f"{value:,.0f}",
                ha="center",
                va="top",
                color="white",
                fontsize=11,
                fontweight="bold",
                zorder=3,
            )
        else:
            ax.text(
                position,
                value + 0.02 * limit,
                f"{value:,.0f}",
                ha="center",
                va="bottom",
                fontsize=11,
                zorder=3,
            )
    ax.set_xticks(list(positions))
    ax.set_xticklabels(labels)
    ax.set_xlim(-0.6, len(values) - 0.4)


def _limit_line(ax, value: float, label: str) -> None:
    ax.axhline(value, color="#c00000", linestyle="--", linewidth=1)
    ax.annotate(
        label,
        xy=(1.0, value),
        xycoords=("axes fraction", "data"),
        xytext=(6, 0),
        textcoords="offset points",
        va="center",
        color="#c00000",
        fontsize=10,
    )


def plot_metric(data, key, axis_label, title, settings, out: Path) -> None:
    fig, (ax_layout, ax_ablation) = plt.subplots(2, 1, figsize=(13, 9))
    limit = settings["cap"] if key != "days_survived" else settings["days"]

    # (a) old vs new layout, one bar per memory size
    variants = sorted(
        (rows for rows in data.values() if rows[0]["family"] in ("old", "new")),
        key=lambda rows: (rows[0]["family"] != "old", rows[0]["memory_bytes"]),
    )
    _bars(
        ax_layout,
        [f"{rows[0]['memory_bytes']} bytes" for rows in variants],
        [mean_of(rows, key) for rows in variants],
        [LAYOUT_COLORS[rows[0]["family"]] for rows in variants],
        limit,
    )
    handles = [
        plt.Rectangle((0, 0), 1, 1, color=LAYOUT_COLORS[family])
        for family in ("old", "new")
    ]
    ax_layout.legend(
        handles,
        [LAYOUT_LABELS[family] for family in ("old", "new")],
        frameon=False,
        loc="upper left",
        bbox_to_anchor=(1.01, 0.75),
    )
    ax_layout.set_xlabel("memory per jellyfish (-M)")
    ax_layout.set_title("(a) Old vs new memory layout", loc="left")

    # (b) the new layout with one component removed
    names = [name for name in ABLATION_LABELS if name in data]
    _bars(
        ax_ablation,
        [textwrap.fill(ABLATION_LABELS[name], 11) for name in names],
        [mean_of(data[name], key) for name in names],
        [LAYOUT_COLORS["new"] if name == "new_full" else "#8c96a8" for name in names],
        limit,
    )
    ax_ablation.set_title(
        "(b) New layout (10 bytes) with one component removed or changed", loc="left"
    )

    limit_label = "simulation end" if key == "days_survived" else "population cap"
    for ax in (ax_layout, ax_ablation):
        ax.set_ylabel(f"mean {axis_label}")
        ax.set_ylim(0, 1.1 * limit)
        ax.grid(True, axis="y", alpha=0.3, zorder=0)
        ax.set_axisbelow(True)
        ax.spines[["top", "right"]].set_visible(False)
        _limit_line(ax, limit, limit_label)

    fig.suptitle(
        f"{title} by Memory Layout\n"
        f"({settings['seeds']} Oceans, {settings['initial']} Jellyfish, "
        f"Lifetime {settings['lifetime']:g} Years, Simulation Length {settings['days']} days)",
        fontweight="bold",
        fontsize=14,
    )
    fig.tight_layout(h_pad=2.5)
    fig.savefig(out, dpi=200)
    plt.close(fig)
    print(f"Wrote {out}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--csv", type=Path, default=None, help="default: newest in results/"
    )
    parser.add_argument(
        "--out-dir", type=Path, default=None, help="default: next to the CSV"
    )
    args = parser.parse_args()

    path = args.csv
    if path is None:
        candidates = sorted(
            p
            for p in RESULTS_DIRECTORY.glob("ablation_*.csv")
            if not p.stem.endswith("_summary")
        )
        if not candidates:
            raise SystemExit(f"no ablation CSV in {RESULTS_DIRECTORY}")
        path = candidates[-1]
    out_dir = args.out_dir or path.parent

    data = load(path)
    first = next(iter(data.values()))[0]
    settings = {
        "seeds": len({row["seed"] for rows in data.values() for row in rows}),
        "initial": first["initial_jellyfish"],
        "lifetime": float(first["lifetime_years"]),
        "days": first["days"],
        "cap": int(first["cap"]),
    }
    for key, axis_label, title in METRICS:
        plot_metric(
            data, key, axis_label, title, settings, out_dir / f"{path.stem}_{key}.png"
        )


if __name__ == "__main__":
    main()
