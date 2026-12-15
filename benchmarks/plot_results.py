"""Draw docs/speedup.png and docs/scaling.png from benchmarks/results.csv.

    python3 benchmarks/plot_results.py

The scaling chart compares the recorded configurations by ratings count. The
worker speedup chart uses the one-worker Spark median for the same dataset as
its denominator and requires at least one multi-worker run on that dataset.
"""

import argparse
import csv
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from run_benchmarks import DATASET_ROWS

ROOT = Path(__file__).resolve().parents[1]
INK = "#1f2933"
MUTED = "#52606d"
BLUE = "#1f4e79"
AMBER = "#b26a00"


def median(values):
    ordered = sorted(values)
    middle = len(ordered) // 2
    return ordered[middle] if len(ordered) % 2 else (ordered[middle - 1] + ordered[middle]) / 2


def load(path):
    with path.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    groups = {}
    for row in rows:
        key = (row["dataset"], row["mode"], int(row["workers"]))
        groups.setdefault(key, []).append(float(row["fit_seconds"]))
    return {key: median(values) for key, values in groups.items()}


def style(ax, title, xlabel, ylabel):
    ax.set_title(title, fontsize=12, color=INK, loc="left")
    ax.set_xlabel(xlabel, fontsize=10, color=MUTED)
    ax.set_ylabel(ylabel, fontsize=10, color=MUTED)
    ax.grid(True, alpha=0.25)
    ax.spines[["top", "right"]].set_visible(False)


def speedup_chart(medians, out):
    datasets = [d for d in DATASET_ROWS if (d, "cluster", 1) in medians
                and any(k[0] == d and k[1] == "cluster" and k[2] > 1 for k in medians)]
    if not datasets:
        print("speedup chart skipped: no dataset has both a one-worker and a multi-worker run")
        return False
    dataset = max(datasets, key=lambda d: sum(k[:2] == (d, "cluster") for k in medians))
    workers = sorted(k[2] for k in medians if k[0] == dataset and k[1] == "cluster")
    base = medians[(dataset, "cluster", 1)]
    measured = [base / medians[(dataset, "cluster", w)] for w in workers]
    fig, ax = plt.subplots(figsize=(7.2, 4.6), dpi=200)
    ax.plot(workers, workers, "--", color=MUTED, linewidth=1.2, label="ideal")
    ax.plot(workers, measured, "-o", color=BLUE, linewidth=2, label=f"measured, {dataset}")
    for w, value in zip(workers, measured):
        ax.annotate(f"{value:.2f}x", (w, value), textcoords="offset points", xytext=(0, 8),
                    ha="center", fontsize=9, color=BLUE)
    ax.set_xticks(workers)
    style(ax, "Worker scaling against the one-worker median", "Spark workers", "speedup")
    ax.legend(frameon=False)
    fig.tight_layout()
    fig.savefig(out, facecolor="white")
    plt.close(fig)
    print(f"wrote {out}")
    return True


def scaling_chart(medians, out):
    datasets = [d for d in DATASET_ROWS if any(k[0] == d for k in medians)]
    if not datasets:
        print("scaling chart skipped: no rows yet")
        return False
    fig, ax = plt.subplots(figsize=(7.2, 4.6), dpi=200)
    configurations = sorted({key[1:] for key in medians}, reverse=True)
    for index, (mode, workers) in enumerate(configurations):
        xs, ys = [], []
        for dataset in datasets:
            key = (dataset, mode, workers)
            if key in medians:
                xs.append(DATASET_ROWS[dataset])
                ys.append(medians[key])
        label = "Spark local" if mode == "local" else f"Spark cluster, {workers} {'worker' if workers == 1 else 'workers'}"
        color = AMBER if mode == "local" else BLUE if workers == 5 else f"C{index + 2}"
        ax.plot(xs, ys, "-o", color=color, linewidth=2, label=label)
    ax.set_xscale("log")
    ax.set_xticks([DATASET_ROWS[d] for d in datasets], [d.upper() for d in datasets])
    ax.minorticks_off()
    ax.set_ylim(bottom=0)
    style(ax, "ALS fit time by dataset size", "ratings (log scale)", "median fit seconds")
    ax.legend(frameon=False)
    fig.tight_layout()
    fig.savefig(out, facecolor="white")
    plt.close(fig)
    print(f"wrote {out}")
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--results", type=Path, default=ROOT / "benchmarks" / "results.csv")
    parser.add_argument("--docs", type=Path, default=ROOT / "docs")
    args = parser.parse_args()
    if not args.results.exists():
        print(f"{args.results} does not exist yet. Run benchmarks/run_benchmarks.py first.")
        return 1
    medians = load(args.results)
    if not medians:
        print(f"{args.results} has no rows yet. Run benchmarks/run_benchmarks.py first.")
        return 1
    args.docs.mkdir(parents=True, exist_ok=True)
    speedup_chart(medians, args.docs / "speedup.png")
    scaling_chart(medians, args.docs / "scaling.png")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
