"""Find the first trailing trade-price window that permits a nonpositive P&L gap."""
import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from .paired_timing_bounds import FEE, cash_slope, load_study


def frontier(envelopes, books):
    candidate = books["five-night"]
    dates = pd.to_datetime(candidate.date)
    keys = ["episode", "date", "step", "contract"]
    rows = []
    for name in ("daily-delta", "one-step"):
        other = books[name]
        if not candidate[keys].equals(other[keys]) or dates.duplicated().any():
            raise ValueError("Both strategies need the same ordered book dates and contracts")
        original = float(candidate.net.sum() - other.net.sum())
        slope = cash_slope(candidate.trade.to_numpy(), FEE) - cash_slope(other.trade.to_numpy(), FEE)
        for window, ranges in sorted(envelopes.items()):
            prices = ranges.loc[dates]
            # For each date choose the minimizing endpoint, jointly for both strategies.
            lower_ref = np.where(slope >= 0, prices.low, prices.high)
            upper_ref = np.where(slope >= 0, prices.high, prices.low)
            rows.append(dict(comparator=name, minutes=window, episodes=candidate.episode.nunique(),
                             sessions=len(dates), original_gap=original,
                             common_min=original + np.dot(slope, lower_ref - prices.close),
                             common_max=original + np.dot(slope, upper_ref - prices.close)))
    result = pd.DataFrame(rows)
    steps = result.groupby("comparator")[["common_min", "common_max"]].diff().dropna()
    if steps.common_min.gt(1e-7).any() or steps.common_max.lt(-1e-7).any():
        raise ValueError("Nested windows must widen or preserve each price range")
    return result


def plot(frame, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.ticker import StrMethodFormatter

    fig, ax = plt.subplots(figsize=(8.0, 4.3), layout="constrained")
    for (name, color, label) in [("daily-delta", "#19675f", "Daily delta"),
                                 ("one-step", "#a04621", "One-step optimizer")]:
        group = frame.loc[frame.comparator.eq(name)]
        ax.plot(group.minutes, group.common_min, color=color, lw=2.3, label=label)
        crossings = group.loc[group.common_min.le(0)]
        if not crossings.empty:
            first = crossings.iloc[0]
            ax.scatter(first.minutes, first.common_min, color=color, s=40, zorder=4)
    ax.axhline(0, color="#444", linewidth=1)
    ax.yaxis.set_major_formatter(StrMethodFormatter("${x:,.0f}"))
    ax.set(xlabel="Window ending at regular close (minutes)",
           ylabel="Lowest five-night P&L advantage",
           title="How far from the close does the hedge comparison hold?")
    ax.grid(axis="y", alpha=0.18)
    ax.spines[["top", "right"]].set_visible(False)
    ax.legend(title="Compared with", frameon=False)
    fig.savefig(path, dpi=160)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--baseline", type=Path, default=Path("work/ledger.csv"))
    parser.add_argument("--horizons", type=Path, default=Path("work/horizon/horizon-ledger.csv"))
    parser.add_argument("--output", type=Path, default=Path("work/timing-frontier"))
    parser.add_argument("--download", action="store_true")
    args = parser.parse_args()
    envelopes, books = load_study(args.data, args.baseline, args.horizons,
                                  download=args.download, windows=range(1, 211))
    frame = frontier(envelopes, books)
    args.output.mkdir(parents=True, exist_ok=True)
    frame.to_csv(args.output / "curve.csv", index=False, float_format="%.12g")
    plot(frame, args.output / "frontier.png")


if __name__ == "__main__":
    main()
