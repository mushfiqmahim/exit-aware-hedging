"""Run the original 2022 one-step baseline (docs/SPX.md) from source archives."""
import argparse
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

from .backtest import POLICIES, intervals, paired_interval, simulate, summarize
from .data import read_market
from .model import estimate_signals

STUDIES = """\
other studies (each also takes --help):
  python -m hedgelab.multiyear --download        nine-year SPY panel (headline result)
  python -m hedgelab.horizon_study --download    2022 SPX five-night vs one-step
  python -m hedgelab.etf_replication --download  2024 SPY replication
  python -m hedgelab.august_study --download     August 2019 SPX pilot
  python -m hedgelab.benchmarks --download       simple-hedge benchmarks
See the module map in hedgelab/__init__.py for the full list."""


def plot_frontier(summary, sensitivity, directory):
    """Plot SPY cost against daily error for the 1 bp risk grid and the simple hedges."""
    fig, ax = plt.subplots(figsize=(7.6, 4.3), layout="constrained")
    grid = sensitivity.loc[sensitivity.bps == 1].sort_values("risk_aversion")
    ax.plot(grid.spy_cost, grid.daily_error, "o-", color="#27766c", label="Cost-aware hedge")
    for name, marker, color in [("delta", "s", "#343a62"), ("statistical", "D", "#be7230")]:
        point = summary.loc[name]
        ax.scatter(point.spy_cost, point.daily_error, marker=marker, color=color, label=name.title())
    main = summary.loc["cost-aware"]
    ax.scatter(main.spy_cost, main.daily_error, s=105, facecolors="none", edgecolors="#122a24",
               label="Primary risk setting")
    ax.set(xlabel="Total modeled SPY trading cost ($)", ylabel="Daily hedging error ($)",
           title="What did extra rebalancing buy?")
    ax.grid(axis="y", alpha=0.2)
    ax.spines[["top", "right"]].set_visible(False)
    ax.legend(frameon=False, fontsize=9)
    fig.savefig(directory / "cost-risk.png", dpi=160)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__, epilog=STUDIES,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--download", action="store_true", help="fetch missing pinned archives")
    parser.add_argument("--output", type=Path, default=Path("work"))
    args = parser.parse_args()
    args.output.mkdir(exist_ok=True, parents=True)
    spy, chains = read_market(args.data, args.download)
    signals = estimate_signals(spy, chains)
    ledgers = {p: simulate(spy, chains, signals, p) for p in POLICIES}
    summary = pd.DataFrame({p: summarize(l) for p, l in ledgers.items()}).T
    summary.index.name = "policy"
    summary.to_csv(args.output / "summary.csv", float_format="%.6f")
    pd.concat(ledgers.values()).to_csv(args.output / "ledger.csv", index=False)
    lo, hi = paired_interval(ledgers["cost-aware"], ledgers["delta"])
    print(summary.to_string(float_format=lambda n: f"{n:,.2f}"))
    print(f"Paired error difference interval, dollars: [{lo:.2f}, {hi:.2f}]")
    pnl = intervals(ledgers["cost-aware"])
    print("Worst cost-aware interval:")
    print(pnl.loc[pnl.net.idxmin(), ["date", "step", "option_pnl", "hedge_pnl", "net"]])
    rows = []
    for bps in (0.5, 1, 2):
        for risk in (0.000025, 0.00005, 0.0001, 0.0002, 0.0004):
            ledger = simulate(spy, chains, signals, "cost-aware", bps, risk)
            rows.append(dict(bps=bps, risk_aversion=risk, **summarize(ledger)))
    sensitivity = pd.DataFrame(rows)
    sensitivity.to_csv(args.output / "sensitivity.csv", index=False, float_format="%.6f")
    plot_frontier(summary, sensitivity, args.output)


if __name__ == "__main__":
    main()
