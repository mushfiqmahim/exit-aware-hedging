"""Model-risk audit: change target-shock skew while preserving its mean and variance."""
import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

import pandas as pd

from .backtest import simulate, summarize
from .data import read_market
from .etf_replication import read_etf_market
from .horizon import dynamic_hedge
from .horizon_study import COST_BPS, RISK_AVERSION, risk_cost, run_study
from .model import estimate_signals


def stress(spy, chains, first_entry, skip_empty_entries=False):
    with TemporaryDirectory() as tmp:
        primary = run_study(spy, chains, first_entry, tmp, skip_empty_entries=skip_empty_entries)
    schedule = primary["schedule"]
    entries = schedule.loc[schedule.included, "entry"]
    baseline = primary["ledger"].query("policy == 'five-night'").reset_index(drop=True)
    shocks = baseline.set_index("decision").target_step
    signals = estimate_signals(spy, chains)
    rows = []
    for probability in (0.4, 0.5, 0.6):
        def rule(target, previous, variance, cost, risk, nights, date):
            return dynamic_hedge(target, previous, variance, cost, risk, nights,
                                 shocks.at[date], up_probability=probability)

        ledger = simulate(spy, chains, signals, "skew-stress", COST_BPS, RISK_AVERSION,
                          first_entry=first_entry, share_rule=rule, entry_dates=entries)
        if not baseline[["episode", "date", "contract"]].equals(ledger[["episode", "date", "contract"]]):
            raise ValueError("Scenario must use the same contracts and dates as the primary rule")
        # A counterfactual on each identical incoming state isolates the tree assumption.
        # A separate comparison below measures positions along actual policy paths.
        same_state_changes = 0
        for event in baseline.loc[baseline.step < 4].itertuples():
            alternative = rule(event.target, event.shares_before, signals.at[event.decision, "variance"],
                               spy.at[event.decision, "close"] * COST_BPS / 10000,
                               RISK_AVERSION, 5 - event.step, event.decision)
            same_state_changes += int(alternative != event.shares_after)
        stats = summarize(ledger)
        rows.append(dict(up_probability=probability, **stats,
                         nonterminal_decisions=int((baseline.step < 4).sum()),
                         changed_on_same_state=same_state_changes,
                         changed_positions=int((baseline.shares_after != ledger.shares_after).sum()),
                         risk_cost_per_day=risk_cost(stats["daily_error"] ** 2,
                                                     stats["spy_cost"] / stats["intervals"])))
    return pd.DataFrame(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--spx-data", type=Path, default=Path("data"))
    parser.add_argument("--etf-data", type=Path, default=Path("data/spy2024"))
    parser.add_argument("--download", action="store_true")
    parser.add_argument("--output", type=Path, default=Path("work/target-skew.csv"))
    args = parser.parse_args()
    spy, chains = read_market(args.spx_data, args.download)
    spx_result = stress(spy, chains, "2022-09-01").assign(panel="SPX 2022")
    spy, chains = read_etf_market(args.etf_data, args.download)
    etf_result = stress(spy, chains, "2024-03-01", skip_empty_entries=True).assign(panel="SPY 2024")
    args.output.parent.mkdir(exist_ok=True, parents=True)
    pd.concat([spx_result, etf_result]).to_csv(args.output, index=False, float_format="%.12g")


if __name__ == "__main__":
    main()
