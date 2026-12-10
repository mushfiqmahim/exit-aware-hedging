"""Post-hoc sensitivity retaining complete episodes in calendar-complete excluded years."""
import argparse
import json
from pathlib import Path

import pandas as pd

from .benchmarks import compare
from .etf_replication import HASHES, inputs, read_year
from .multiyear import audit_positions, expiration_codes, observed_dates, summarize_years


def run(directory, primary, output, download=False):
    import exchange_calendars as xcals

    coverage = pd.read_csv(primary / "coverage.csv")
    annual = pd.read_csv(primary / "annual.csv")
    if set(annual.year) != set(coverage.loc[coverage.status == "included", "year"]):
        raise ValueError("Primary coverage and scored years disagree")
    inactive = coverage.loc[coverage.status == "selected contract lost a required mark", "year"]
    if set(inactive) != {2017, 2021}:
        raise ValueError("Sensitivity applies specifically to the 2017 and 2021 mark gaps")
    hashes = json.loads(Path(__file__).with_name("spy_year_hashes.json").read_text())
    calendar = xcals.get_calendar("XNYS", start="2009-12-01", end="2026-04-30").sessions
    stock = "underlying_prices.parquet"
    inputs(directory, download, {stock: HASHES[stock]})
    extras, skipped = [], []
    for year in inactive:
        name = f"options_{year}.parquet"
        inputs(directory, download, {name: hashes[name]})
        expected = calendar[calendar.year == year]
        if (not observed_dates(directory / stock, year).equals(expected)
                or not observed_dates(directory / name).equals(expected)):
            raise ValueError(f"Annual calendar incomplete for {year}")
        spy, chains = read_year(directory, year, len(expected), expiration_codes(year, calendar))
        first = spy.index[spy.index.month == 3][0]
        grid = audit_positions(spy, chains, first)
        skipped.append(grid.loc[grid.reason != "included"])
        kept = grid.loc[grid.reason == "included", "entry"]
        stats, _ = compare(spy, chains, first, entry_dates=kept)
        extras.append(stats.assign(year=year))
    extras = pd.concat(extras, ignore_index=True)
    combined, _ = summarize_years(pd.concat([annual, extras], ignore_index=True))
    output.mkdir(parents=True, exist_ok=True)
    extras.to_csv(output / "extra-years.csv", index=False, float_format="%.12g")
    pd.concat(skipped).to_csv(output / "excluded-episodes.csv", index=False)
    combined.to_csv(output / "expanded-contrasts.csv", index=False, float_format="%.12g")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data/spy-panel"))
    parser.add_argument("--primary", type=Path, default=Path("results/spy-panel"))
    parser.add_argument("--output", type=Path, default=Path("work/available-cases"))
    parser.add_argument("--download", action="store_true")
    args = parser.parse_args()
    run(args.data, args.primary, args.output, args.download)


if __name__ == "__main__":
    main()
