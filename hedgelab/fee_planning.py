"""Plan SPY orders at one assumed rate, then charge a second rate on those orders."""
import argparse
from pathlib import Path

import pandas as pd

from .backtest import simulate, summarize
from .etf_replication import read_etf_market
from .horizon import dynamic_hedge
from .horizon_study import RISK_AVERSION, risk_cost, target_step_history
from .model import eligible, estimate_signals

RATES = (0.10, 0.25, 0.50, 1.00, 2.00)


def charge(ledger, rate):
    """Replace the original hedge costs and net P&L while retaining all trades."""
    charged = ledger.copy()
    charged["spy_cost"] = charged.notional * rate / 10000
    charged["net"] = charged.gross - charged.option_cost - charged.spy_cost
    return charged


def cost_grid(spy, chains, first_entry):
    signals = estimate_signals(spy, chains)
    steps = target_step_history(spy, chains, signals)
    start = spy.index.get_loc(pd.Timestamp(first_entry))
    entries = [spy.index[i] for i in range(start, len(spy) - 5, 6)
               if not eligible(chains[spy.index[i - 1]]).empty]

    def plan(target, previous, variance, cost, risk, nights, date):
        return dynamic_hedge(target, previous, variance, cost, risk, nights, steps.at[date])

    policies = [("daily-delta", "delta", None), ("one-step", "cost-aware", None),
                ("five-night", "custom", plan)]
    rows = []
    for name, engine_policy, rule in policies:
        for planned in RATES:
            ledger = simulate(spy, chains, signals, engine_policy, planned, RISK_AVERSION,
                              first_entry=first_entry, entry_dates=entries, share_rule=rule)
            for paid in RATES:
                metrics = summarize(charge(ledger, paid))
                metrics["risk_cost_per_day"] = risk_cost(metrics["daily_error"] ** 2,
                                                         metrics["spy_cost"] / metrics["intervals"])
                rows.append(dict(policy=name, planned_bps=planned, charged_bps=paid, **metrics))
    grid = pd.DataFrame(rows)
    scores = grid.set_index(["policy", "planned_bps", "charged_bps"]).risk_cost_per_day
    grid["score_minus_daily_delta"] = [
        row.risk_cost_per_day - scores.loc["daily-delta", row.planned_bps, row.charged_bps]
        for row in grid.itertuples()]
    grid["score_minus_same_policy_1bp_plan"] = [
        row.risk_cost_per_day - scores.loc[row.policy, 1.0, row.charged_bps]
        for row in grid.itertuples()]
    return grid


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data/spy2024"))
    parser.add_argument("--output", type=Path, default=Path("work/fee-planning.csv"))
    parser.add_argument("--download", action="store_true")
    args = parser.parse_args()
    spy, chains = read_etf_market(args.data, args.download)
    result = cost_grid(spy, chains, "2024-03-01")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    result.to_csv(args.output, index=False, float_format="%.12g")


if __name__ == "__main__":
    main()
