"""
graph for Experiment 1

Plots the response time of every operation in the baseline and 100 ms delay runs on
one log-scale axis, with reference lines at 3 and 5 round trips.

    python3 plot_exp1.py
    python3 plot_exp1.py --rtt 200.56    # measured ping RTT under delay (ms)

Reads  results/exp1_baseline.csv and results/exp1_latency.csv
Writes figures/exp1_latency.pdf (for LaTeX) and figures/exp1_latency.png
"""

import argparse
import csv
import os
import statistics

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter

TEXT = "#191919"
TEXT_2 = "#666666"
GRID = "#e5e5e5"
REF = "#9a9a9a"
LATENCY = "#257de0"    # series 1
BASELINE = "#f47230"   # series 2


def load(path):
    ops, ms = [], []
    with open(path, newline="") as f:
        for row in csv.DictReader(f):
            if row["ok"] == "True":
                ops.append(int(row["op"]))
                ms.append(float(row["response_ms"]))
    return ops, ms


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--baseline", default="saved_results/exp1_results/exp1_baseline.csv")
    ap.add_argument("--latency", default="saved_results/exp1_results/exp1_latency.csv")
    ap.add_argument("--rtt", type=float, default=200.56, help="ping RTT under delay (ms)")
    ap.add_argument("--out", default="figures/exp1_latency")
    args = ap.parse_args()

    b_ops, b_ms = load(args.baseline)
    l_ops, l_ms = load(args.latency)

    plt.rcParams.update({
        "font.family": "DejaVu Sans", "font.size": 9,
        "text.color": TEXT, "axes.labelcolor": TEXT,
        "xtick.color": TEXT_2, "ytick.color": TEXT_2,
    })
    fig, ax = plt.subplots(figsize=(7.0, 3.6))

    # Reference lines: what N round trips cost under the delay
    for n, text in [(3, "3 round trips (protocol alone)"), (5, "5 round trips")]:
        y = n * args.rtt
        ax.axhline(y, color=REF, lw=1, ls=(0, (4, 3)), zorder=1)
        ax.text(1, y / 1.06, f"{text}: {y:.0f} ms", color=TEXT_2, fontsize=8, va="top")

    # Data
    for ops, ms, color in [(l_ops, l_ms, LATENCY), (b_ops, b_ms, BASELINE)]:
        ax.plot(ops, ms, color=color, lw=2, zorder=3, solid_capstyle="round")
        ax.plot(ops, ms, "o", ms=4.5, color=color, mec="white", mew=1, zorder=4)

    # Direct labels at the right end (no legend needed)
    x_end = max(l_ops + b_ops)
    ax.text(x_end + 0.6, statistics.median(l_ms),
            f"100 ms delay\nmedian {statistics.median(l_ms):.0f} ms",
            color=TEXT, fontsize=8.5, va="center")
    ax.text(x_end + 0.6, statistics.median(b_ms),
            f"Baseline\nmedian {statistics.median(b_ms):.1f} ms",
            color=TEXT, fontsize=8.5, va="center")

    # Call out the first two ROs on the new connection
    if len(l_ms) >= 2:
        ax.annotate("ROs 1–2: new connection,\nTCP windows still growing",
                    xy=(2, l_ms[1]), xytext=(5.5, l_ms[0] * 1.05),
                    color=TEXT_2, fontsize=8, va="center",
                    arrowprops=dict(arrowstyle="-", color=REF, lw=1))

    ax.set_yscale("log")
    ax.set_ylim(1, 5000)
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:g}"))
    ax.set_xlim(0.5, x_end + 0.5)
    ax.set_xticks([1, 5, 10, 15, 20, 25, 30])
    ax.set_xlabel("Representative Operation #")
    ax.set_ylabel("Response time (ms, log scale)")

    ax.grid(axis="y", which="major", color=GRID, lw=0.8)
    ax.set_axisbelow(True)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(GRID)
    ax.tick_params(length=0)

    fig.subplots_adjust(left=0.09, right=0.84, top=0.96, bottom=0.14)
    os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
    fig.savefig(args.out + ".pdf")
    fig.savefig(args.out + ".png", dpi=200)
    print(f"saved {args.out}.pdf and {args.out}.png")


if __name__ == "__main__":
    main()