"""Plot within-year paired score changes for the fixed SPY panel."""
import argparse
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--annual", type=Path, default=Path("results/spy-panel/annual.csv"))
    parser.add_argument("--output", type=Path, default=Path("work/annual-comparison.png"))
    args = parser.parse_args()
    scores = pd.read_csv(args.annual).pivot(index="year", columns="policy", values="risk_cost_per_day")
    years = np.arange(len(scores))
    fig, ax = plt.subplots(figsize=(8.2, 4.7), layout="constrained")
    comparisons = [("one-step", "One-step cost-aware", "#186557", "o", 0.18),
                   ("daily-delta", "Daily delta", "#b74f21", "s", 0),
                   ("matched-entry-then-one-step", "Same entry, then one-step", "#414f7a", "^", -0.18)]
    for name, label, color, marker, offset in comparisons:
        ax.scatter(scores["five-night"] - scores[name], years + offset, label=label,
                   color=color, marker=marker, s=35, zorder=3)
    ax.axvline(0, color="#393939", lw=1)
    ax.set_yticks(years, labels=scores.index)
    ax.invert_yaxis()
    ax.grid(axis="y", alpha=0.15)
    ax.spines[["top", "right", "left"]].set_visible(False)
    ax.set_xlabel("Five-night score minus comparison score ($ per held interval)")
    ax.set_title("How much did five-night planning change the score?", loc="left", pad=12)
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.16), frameon=False, ncol=3, fontsize=9)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(args.output, dpi=150)
    plt.close(fig)


if __name__ == "__main__":
    main()
