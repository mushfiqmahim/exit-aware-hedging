"""Revalue the prespecified annual hedge comparisons at a $500 initial SPY price."""
import argparse
import json
from pathlib import Path

import pandas as pd

from .benchmarks import compare
from .etf_replication import HASHES, inputs, read_year
from .horizon_study import RISK_AVERSION
from .multiyear import expiration_codes


def price_scale(spy, first_entry):
    index = spy.index.get_loc(first_entry)
    if index == 0:
        raise ValueError("Need the last close before the year's first entry")
    close = spy.close.iloc[index - 1]
    if pd.isna(close) or close <= 0:
        raise ValueError("Need a positive opening reference price")
    return close, 500 / close


def run(directory, panel, output, download=False):
    import exchange_calendars as xcals

    coverage = pd.read_csv(panel / "coverage.csv").set_index("year")
    annual = pd.read_csv(panel / "annual.csv")
    hashes = json.loads(Path(__file__).with_name("spy_year_hashes.json").read_text())
    inputs(directory, download, {"underlying_prices.parquet": HASHES["underlying_prices.parquet"]})
    calendar = xcals.get_calendar("XNYS", start="2009-12-01", end="2026-04-30").sessions
    rows = []
    for year, audit in coverage.loc[coverage.status == "included"].iterrows():
        name = f"options_{year}.parquet"
        inputs(directory, download, {name: hashes[name]})
        spy, chains = read_year(directory, year, audit.expected_sessions, expiration_codes(year, calendar))
        start = spy.index[spy.index.month == 3][0]
        close, factor = price_scale(spy, start)
        risk = RISK_AVERSION * factor
        measures, _ = compare(spy, chains, start, risk_aversion=risk)
        scaled = measures.set_index("policy")
        fixed = annual.loc[annual.year.eq(year)].set_index("policy")
        if not scaled.episodes.equals(fixed.episodes):
            raise ValueError(f"Episode count differs from the main panel for {year}")
        for ref in ("one-step", "daily-delta"):
            difference = scaled.at["five-night", "risk_cost_per_day"] - scaled.at[ref, "risk_cost_per_day"]
            baseline = fixed.at["five-night", "risk_cost_per_day"] - fixed.at[ref, "risk_cost_per_day"]
            rows.append(dict(year=year, reference=ref, episodes=scaled.at[ref, "episodes"],
                             prior_close=close, price_factor=factor, risk_aversion=risk,
                             normalized_difference=factor * difference,
                             fixed_dollar_difference=baseline))
    result = pd.DataFrame(rows)
    output.parent.mkdir(exist_ok=True, parents=True)
    result.to_csv(output, index=False, float_format="%.12g")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data/spy-panel"))
    parser.add_argument("--panel", type=Path, default=Path("results/spy-panel"))
    parser.add_argument("--output", type=Path, default=Path("work/price-scale.csv"))
    parser.add_argument("--download", action="store_true")
    args = parser.parse_args()
    run(args.data, args.panel, args.output, args.download)


if __name__ == "__main__":
    main()
