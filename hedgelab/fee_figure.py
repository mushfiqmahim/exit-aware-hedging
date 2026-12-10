"""Plot observed risk–cost score gaps across the planning and charged fee grid."""
import argparse
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap, TwoSlopeNorm
import pandas as pd


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--grid", type=Path, default=Path("results/fee-planning.csv"))
    parser.add_argument("--output", type=Path, default=Path("work/fee-planning.png"))
    args = parser.parse_args()
    grid = pd.read_csv(args.grid)
    cells = (grid.loc[grid.policy.eq("five-night")]
             .pivot(index="planned_bps", columns="charged_bps", values="score_minus_daily_delta")
             .sort_index().sort_index(axis=1))
    if cells.isna().any().any() or not cells.index.equals(cells.columns):
        raise ValueError("Expected a complete square planning and charged cost grid")
    # Negative values favor five-night. Center the colors on the break-even score.
    bounds = max(cells.abs().max().max(), 1e-12)
    norm = TwoSlopeNorm(vmin=-bounds, vcenter=0, vmax=bounds)
    colors = LinearSegmentedColormap.from_list("score_gap", ["#13746a", "#f8f7f1", "#ac502c"])
    fig, ax = plt.subplots(figsize=(7.5, 5))
    fig.subplots_adjust(left=0.20, right=0.93, top=0.77, bottom=0.14)
    ax.imshow(cells, cmap=colors, norm=norm, aspect="auto")
    for row in range(len(cells)):
        for col in range(len(cells.columns)):
            value = cells.iloc[row, col]
            ax.text(col, row, f"{value:+.3f}", ha="center", va="center", fontsize=11,
                    color="white" if abs(value) > 0.63 * bounds else "#1a2827")
    labels = [f"{rate:.2f}" for rate in cells.index]
    ax.set_xticks(range(len(labels)), labels=labels)
    ax.set_yticks(range(len(labels)), labels=labels)
    ax.set_xlabel("One-way SPY cost charged (basis points)", labelpad=9)
    ax.set_ylabel("Cost used to plan orders (bp)", labelpad=10)
    ax.tick_params(length=0, pad=6)
    for spine in ax.spines.values():
        spine.set_visible(False)
    fig.text(0.08, 0.92, "When does five-night hedging beat daily delta?", fontsize=16, weight="bold")
    fig.text(0.08, 0.85, "2024 SPY puts   ·   Score difference in dollars per held interval\n"
                         "Negative favors five-night. Positive favors daily delta.", fontsize=10)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(args.output, dpi=165, facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    main()
