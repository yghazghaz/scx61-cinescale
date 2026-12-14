"""Draw docs/architecture.png: which process runs where, and what moves between them.

    python3 docs/make_architecture.py

The picture follows docker-compose.yml: one host, one Docker bridge, node0 running
the Spark master and the driver, and node1 through node5 each running one worker.
"""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "architecture.png"

INK = "#1f2933"
MUTED = "#52606d"
BLUE = "#1f4e79"
BLUE_FILL = "#e8f0f8"
GREEN = "#1b5e20"
GREEN_FILL = "#e8f4ea"
AMBER = "#8a5a00"
AMBER_FILL = "#fdf3e0"
GREY = "#f4f6f8"


def box(ax, x, y, w, h, fill, edge, radius=0.02, width=1.4):
    ax.add_patch(FancyBboxPatch(
        (x, y), w, h,
        boxstyle=f"round,pad=0.008,rounding_size={radius}",
        linewidth=width, edgecolor=edge, facecolor=fill, zorder=2,
    ))


def label(ax, x, y, text, size=10, color=INK, weight="normal", ha="center", va="center"):
    ax.text(x, y, text, fontsize=size, color=color, fontweight=weight, ha=ha, va=va, zorder=5)


def arrow(ax, start, end, text=None, color=MUTED, rad=0.0, style="-|>", text_at=None, size=9, ha="center"):
    ax.add_patch(FancyArrowPatch(
        start, end, arrowstyle=style, mutation_scale=13, linewidth=1.4, color=color,
        shrinkA=4, shrinkB=4, zorder=4, connectionstyle=f"arc3,rad={rad}",
    ))
    if text:
        px, py = text_at if text_at else ((start[0] + end[0]) / 2, (start[1] + end[1]) / 2)
        label(ax, px, py, text, size=size, color=color, ha=ha)


def main():
    fig, ax = plt.subplots(figsize=(14, 8.4), dpi=200)
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 100)
    ax.axis("off")

    label(ax, 50, 96.5, "CineScale on Docker Compose", size=15, weight="bold")
    label(ax, 50, 92.8, "One host · clusternet bridge · shared read-only ratings files",
          size=9.5, color=MUTED)

    box(ax, 2, 5, 96, 85, GREY, MUTED, radius=0.03, width=1.2)

    # node0
    box(ax, 4, 26, 42, 60, BLUE_FILL, BLUE)
    label(ax, 25, 83, "node0", size=12, weight="bold", color=BLUE)
    label(ax, 25, 79.5, "Spark master + driver", size=9.5, color=MUTED)

    box(ax, 7, 68, 36, 9.5, "white", BLUE)
    label(ax, 25, 74.6, "Spark master", size=10.5, weight="bold", color=BLUE)
    label(ax, 25, 71, "allocates executors  ·  :7077  ·  host UI :18080", size=8.4, color=MUTED)

    box(ax, 7, 52, 36, 12, "white", GREEN)
    label(ax, 25, 60.6, "Spark driver: src/distributed/train_spark.py", size=9.4, weight="bold", color=GREEN)
    label(ax, 25, 57.2, "reads ratings, fits the ALS model,", size=8.6, color=MUTED)
    label(ax, 25, 54.4, "scores the held-out pairs, ranks recommendations", size=8.6, color=MUTED)

    box(ax, 7, 36, 36, 11, "white", AMBER)
    label(ax, 25, 43.4, "Serial baseline: src/serial/train.py", size=9.4, weight="bold", color=AMBER)
    label(ax, 25, 39.8, "one NumPy process, BLAS limited to 1 thread,", size=8.6, color=MUTED)
    label(ax, 25, 37.2, "the correctness reference for the Spark run", size=8.6, color=MUTED)

    # workers
    label(ax, 79, 83, "Five Spark workers", size=12, weight="bold", color=GREEN)
    for index in range(1, 6):
        y = 69 - (index - 1) * 10
        box(ax, 65, y, 28, 7, GREEN_FILL, GREEN)
        label(ax, 79, y + 3.5, f"node{index} · 1 core · 1 GiB executor heap", size=8.4, color=GREEN)
        arrow(ax, (58, y + 3.5), (65, y + 3.5), color=BLUE)

    ax.plot([58, 58], [32.5, 73], color=BLUE, linewidth=1.4)
    arrow(ax, (43, 74), (58, 73), "register", color=BLUE, style="<|-|>", text_at=(51, 77), size=8.4)
    arrow(ax, (43, 58), (58, 58), "run tasks", color=GREEN, style="<|-|>", text_at=(51, 61), size=8.4)
    # driver -> master
    arrow(ax, (25, 64.2), (25, 67.8), color=GREEN)
    label(ax, 26.5, 66, "submit", size=8.6, color=GREEN, ha="left")

    # explanation box
    box(ax, 4, 8, 92, 15, "white", MUTED)
    label(ax, 50, 20.6, "What moves between the processes, per ALS iteration", size=10.2, weight="bold")
    lines = [
        "Spark partitions ratings and factor blocks across its executors.",
        "With movie factors fixed, executors solve the user blocks in parallel. With user factors fixed, they solve the movie blocks.",
        "Spark shuffles factor blocks between executors so the next set of solves has the factors it needs.",
    ]
    for index, line in enumerate(lines):
        label(ax, 50, 16.6 - index * 2.6, line, size=8.3, color=MUTED)

    label(ax, 50, 2.2, "All six containers share the same host CPU, RAM, and disk.",
          size=9, color=MUTED)

    fig.savefig(OUT, bbox_inches="tight", facecolor="white")
    print(f"wrote {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
