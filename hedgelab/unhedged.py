"""Compare the same short puts with and without an underlying hedge."""
import argparse
import json
from pathlib import Path

import pandas as pd

from .backtest import simulate, summarize
from .etf_replication import HASHES, inputs, read_etf_market, read_year
from .horizon_study import risk_cost
from .model import estimate_signals
from .multiyear import audit_positions, expiration_codes


def compare_unhedged(spy, chains, summary):
    start = spy.index[spy.index.month == 3][0]
    schedule = audit_positions(spy, chains, start)
    if (schedule.reason == "missing selected mark").any():
        raise ValueError("Excluded year with an unavailable selected mark")
    entries = pd.to_datetime(schedule.loc[schedule.reason == "included", "entry"])
    ledger = simulate(spy, chains, estimate_signals(spy, chains), "unhedged",
                      first_entry=start, entry_dates=entries)
    bare = summarize(ledger)
    if bare["shares_traded"] or bare["spy_cost"] or not ledger.hedge_pnl.eq(0).all():
        raise ValueError("Unexpected hedge transaction")
    bare_score = risk_cost(bare["daily_error"] ** 2, 0.0)
    rows = []
    for label in ("one-step", "five-night"):
        hedged = summary.loc[label]
        if int(hedged.episodes) != bare["episodes"] or abs(hedged.option_cost - bare["option_cost"]) > 1e-6:
            raise ValueError("Option episode counts or common option costs disagree")
        # The stored baseline tables are rounded. With no share trades both books are identical.
        error = hedged.daily_error if hedged.shares_traded else bare["daily_error"]
        score = hedged.risk_cost_per_day if hedged.shares_traded else bare_score
        rows.append(dict(policy=label, episodes=bare["episodes"], intervals=bare["intervals"],
                         unhedged_error=bare["daily_error"], hedged_error=error,
                         error_ratio=error / bare["daily_error"],
                         unhedged_score=bare_score, hedged_score=score,
                         score_difference=score - bare_score,
                         unhedged_net_pnl=bare["net_pnl"], hedged_net_pnl=hedged.net_pnl))
    return pd.DataFrame(rows)


def main():
    import exchange_calendars as xcals

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data/spy-panel"))
    parser.add_argument("--etf-data", type=Path, default=Path("data/spy2024"))
    parser.add_argument("--download", action="store_true")
    parser.add_argument("--output", type=Path, default=Path("work/unhedged.csv"))
    args = parser.parse_args()
    coverage = pd.read_csv("results/spy-panel/coverage.csv").set_index("year")
    annual = pd.read_csv("results/spy-panel/annual.csv")
    hashes = json.loads(Path(__file__).with_name("spy_year_hashes.json").read_text())
    calendar = xcals.get_calendar("XNYS", start="2009-12-01", end="2026-04-30").sessions
    inputs(args.data, args.download, {"underlying_prices.parquet": HASHES["underlying_prices.parquet"]})
    rows = []
    for year, audit in coverage.loc[coverage.status == "included"].iterrows():
        name = f"options_{year}.parquet"
        inputs(args.data, args.download, {name: hashes[name]})
        spy, chains = read_year(args.data, year, audit.expected_sessions, expiration_codes(year, calendar))
        summary = annual.loc[annual.year == year].set_index("policy")
        rows.append(compare_unhedged(spy, chains, summary).assign(year=year, sample="panel"))
    spy, chains = read_etf_market(args.etf_data, args.download)
    ref = pd.read_csv("results/spy2024/horizon-summary.csv", index_col="policy")
    rows.append(compare_unhedged(spy, chains, ref).assign(year=2024, sample="separate ETF study"))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    pd.concat(rows).to_csv(args.output, index=False, float_format="%.12g")


if __name__ == "__main__":
    main()
