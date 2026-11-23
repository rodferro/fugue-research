"""Figure: target against achieved dissonance per subject, test split (WTC I).

x = the target, Bach's own exposition level; y = the engine's level (seeds
pooled). Filled: the engine given that target. Hollow gray: the engine with no
target, at the same subject. A thin segment joins the two, so each subject's
move onto the diagonal is visible.

    python scripts/fig_controllability.py results/controllability-subjects.csv results/figures/controllability-test
"""
import csv
import json
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

SERIES = "#2a78d6"   # categorical slot 1
CONTEXT = "#8f8e88"  # neutral context
INK, INK2, GRID = "#0b0b0b", "#52514e", "#e6e5e1"


def main(path, out, ci_path="results/controllability.json"):
    rows = [r for r in csv.DictReader(open(path)) if r["split"] == "test"]
    ci = {(d["voices"], d["arm"]): d for d in json.load(open(ci_path))["results"] if d["split"] == "test"}
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 8, "axes.edgecolor": INK2, "axes.labelcolor": INK,
                         "xtick.color": INK2, "ytick.color": INK2, "axes.linewidth": 0.6})
    fig, axes = plt.subplots(1, 2, figsize=(6.8, 3.3), constrained_layout=True)
    for ax, nv in zip(axes, ("3", "4")):
        rs = [r for r in rows if r["voices"] == nv]
        x = [float(r["target_tgtexpo"]) for r in rs]
        y = [float(r["tgtexpo"]) for r in rs]
        y0 = [float(r["soft"]) for r in rs]
        hi = max(x + y + y0) * 1.08
        ax.plot([0, hi], [0, hi], color=INK2, lw=0.8, ls=(0, (4, 3)), zorder=1, label="achieved = target")
        for xi, a, b in zip(x, y0, y):
            ax.plot([xi, xi], [a, b], color=GRID, lw=1.2, zorder=2, solid_capstyle="round")
        ax.scatter(x, y0, s=34, facecolors="white", edgecolors=CONTEXT, linewidths=1.2, zorder=3, label="no target")
        ax.scatter(x, y, s=34, color=SERIES, edgecolors="white", linewidths=1.0, zorder=4, label="target = Bach's level")
        a, b = ci[(int(nv), "tgtexpo")], ci[(int(nv), "soft")]
        ax.set_title(f"{nv} voices · {len(rs)} subjects", color=INK, fontsize=9, loc="left")
        ax.text(0.03, 0.97, f"r with target {a['r']:.2f} [{a['r_ci'][0]:.2f}, {a['r_ci'][1]:.2f}]\n"
                             f"r with no target {b['r']:.2f} [{b['r_ci'][0]:.2f}, {b['r_ci'][1]:.2f}]",
                transform=ax.transAxes, va="top", ha="left", color=INK2, fontsize=7, linespacing=1.4)
        ax.set_xlim(0, hi); ax.set_ylim(0, hi); ax.set_aspect("equal")
        ax.grid(color=GRID, lw=0.5); ax.set_axisbelow(True)
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)
        ax.set_xlabel("Target: Bach's exposition (dissonances per bar)")
    axes[0].set_ylabel("Engine's exposition (dissonances per bar)")
    axes[1].legend(loc="lower right", frameon=False, fontsize=7, handletextpad=0.3)
    for ext in ("pdf", "png"):
        fig.savefig(f"{out}.{ext}", dpi=200)


if __name__ == "__main__":
    main(*sys.argv[1:])
