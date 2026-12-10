"""Fixed-risk SPY panel with full-year coverage checks and equal-year weighting."""
import argparse
import json
from pathlib import Path

import pandas as pd

from .backtest import EPISODE_CLOSES, LAST_STEP
from .benchmarks import compare
from .etf_replication import HASHES, inputs, read_year
from .model import eligible, select_put

YEARS = (*range(2010, 2024), 2025)


def expiration_codes(year, calendar):
    """Calendar-coded standard monthly listings through the following March."""
    result = set()
    for month in pd.date_range(f"{year}-01-01", periods=15, freq="MS"):
        third_friday = month + pd.offsets.WeekOfMonth(week=2, weekday=4)
        saturday = third_friday + pd.Timedelta(days=1)
        if third_friday < pd.Timestamp("2015-02-01"):
            result.add(saturday)
        else:
            last_session = calendar[calendar <= third_friday][-1]
            result.update([last_session, saturday])  # grandfathered Saturday series
    return result


def observed_dates(path, year=None):
    """Sorted unique ``date`` values in a parquet file, optionally for one calendar year."""
    filters = None
    if year is not None:
        filters = [("date", ">=", f"{year}-01-01"), ("date", "<=", f"{year}-12-31")]
    values = pd.read_parquet(path, columns=["date"], filters=filters).date.unique()
    return pd.DatetimeIndex(values).sort_values()


def date_list(dates):
    """Join dates as ``YYYY-MM-DD`` separated by ``|`` for one CSV cell."""
    return "|".join(dates.strftime("%Y-%m-%d"))


def audit_positions(spy, chains, start):
    """Record unavailable planned quotes without using future marks to select contracts."""
    idx = spy.index.get_loc(start)
    records = []
    for i in range(idx, len(spy) - LAST_STEP, EPISODE_CLOSES):
        decision, entry = spy.index[i - 1], spy.index[i]
        pool = chains[decision]
        contract, reason, missing = "", "included", []
        if eligible(pool).empty:
            reason = "no eligible contract"
        else:
            contract = select_put(pool)
            missing = [day for day in spy.index[i:i + EPISODE_CLOSES] if contract not in chains[day].index]
            if missing:
                reason = "missing selected mark"
        records.append(dict(year=entry.year, entry=entry.date(), decision=decision.date(),
                            reason=reason, missing_dates=date_list(pd.DatetimeIndex(missing))))
    return pd.DataFrame(records)


def summarize_years(annual):
    """Compare ``five-night`` with every other policy, weighting each year equally.

    ``annual`` has one row per year and policy with ``risk_cost_per_day``.
    Returns ``(contrasts, leave_year_out)``: per reference policy, the count of
    years where five-night scored lower, the mean, min and max of the annual
    differences (five-night minus reference) and the mean without 2022; then
    the mean difference with each single year dropped.
    """
    scores = annual.pivot(index="year", columns="policy", values="risk_cost_per_day")
    if scores.isna().any().any():
        raise ValueError("Panel requires the same policies in every included year")
    diffs = scores.rsub(scores["five-night"], axis=0).drop(columns="five-night")
    rows, leave = [], []
    for ref, diff in diffs.items():
        rows.append(dict(reference=ref, years=len(diff), improved_years=(diff < 0).sum(),
                         mean_difference=diff.mean(), min_difference=diff.min(),
                         max_difference=diff.max(), mean_excluding_2022=diff.drop(2022, errors="ignore").mean()))
        leave.extend(dict(reference=ref, omitted_year=y, remaining_mean=diff.drop(y).mean())
                     for y in diff.index)
    return pd.DataFrame(rows), pd.DataFrame(leave)


def plot_tradeoff(annual, path):
    """Split five-night's annual score difference against daily delta and one-step into fee and risk parts."""
    import matplotlib.pyplot as plt

    policies = annual.set_index(["policy", "year"]).sort_index()
    candidate = policies.loc["five-night"]
    panels = [("daily-delta", "vs. daily delta"), ("one-step", "vs. one-step")]
    fig, axes = plt.subplots(1, 2, figsize=(10, 4.8), sharey=True, sharex=True, layout="constrained")
    for ax, (name, label) in zip(axes, panels):
        reference = policies.loc[name]
        cost = (candidate.spy_cost - reference.spy_cost) / reference.intervals
        score = candidate.risk_cost_per_day - reference.risk_cost_per_day
        years = score.index.astype(str)
        ax.barh(years, cost, color="#ba7020", label="Change in SPY fees")
        ax.barh(years, score - cost, color="#30877d", label="Change in risk penalty")
        ax.plot(score, years, "D", color="#302f48", markersize=5, label="Net change in score")
        ax.axvline(0, color="#555555", linewidth=0.8)
        ax.set_title(f"Five-night {label}", loc="left")
        ax.spines[["top", "right"]].set_visible(False)
        ax.grid(axis="x", alpha=0.2)
        ax.set_xlabel("Five-night minus comparator, $ per held interval\n(left of 0 = five-night better)")
    axes[0].invert_yaxis()
    handles = dict(zip(*axes[0].get_legend_handles_labels()[::-1]))
    order = ["Net change in score", "Change in SPY fees", "Change in risk penalty"]
    fig.legend([handles[label] for label in order], order, loc="outside lower center", ncol=3, frameon=False)
    fig.suptitle("Risk-and-cost score difference by year (one short SPY put per position, 1 bp fee)",
                 x=0.01, ha="left")
    fig.savefig(path, dpi=150)
    plt.close(fig)


def run(directory, output, download):
    """Audit each year's coverage, run ``benchmarks.compare`` on complete years, write CSVs.

    A year is skipped (and recorded in ``coverage.csv``) when the stock or
    option sessions differ from the XNYS calendar, or when a selected contract
    lacks a mark on a day it is held. Needs the ``research`` extra
    (pyarrow, exchange-calendars).
    """
    import exchange_calendars as xcals

    hashes = json.loads(Path(__file__).with_name("spy_year_hashes.json").read_text())
    calendar = xcals.get_calendar("XNYS", start="2009-12-01", end="2026-04-30").sessions
    stock_name = "underlying_prices.parquet"
    inputs(directory, download, {stock_name: HASHES[stock_name]})
    annual, audit, exceptions = [], [], []
    output.mkdir(parents=True, exist_ok=True)
    for year in YEARS:
        name = f"options_{year}.parquet"
        inputs(directory, download, {name: hashes[name]})
        expected = calendar[calendar.year == year]
        stock_days = observed_dates(directory / stock_name, year)
        option_days = observed_dates(directory / name)
        # Include the individual option dates in the audit even if the stock archive is truncated.
        row = dict(year=year, expected_sessions=len(expected), stock_sessions=len(stock_days),
                   option_sessions=len(option_days), missing_stock=date_list(expected.difference(stock_days)),
                   missing_options=date_list(expected.difference(option_days)),
                   extra_stock=date_list(stock_days.difference(expected)),
                   extra_options=date_list(option_days.difference(expected)))
        audit.append(row)
        if not stock_days.equals(expected) or not option_days.equals(expected):
            row["status"] = "incomplete calendar"
            continue
        spy, chains = read_year(directory, year, len(expected), expiration_codes(year, calendar))
        start = spy.index[spy.index.month == 3][0]
        schedule = audit_positions(spy, chains, start)
        exceptions.append(schedule.loc[schedule.reason != "included"])
        row["scheduled"] = len(schedule)
        row["empty_selections"] = int((schedule.reason == "no eligible contract").sum())
        row["missing_mark_episodes"] = int((schedule.reason == "missing selected mark").sum())
        if row["missing_mark_episodes"]:
            row["status"] = "selected contract lost a required mark"
            continue
        results, _ = compare(spy, chains, start)
        row["status"] = "included"
        annual.append(results.assign(year=year))
        print(year, row["status"], int(results.episodes.iloc[0]), flush=True)
    annual = pd.concat(annual, ignore_index=True)
    contrasts, leave_one = summarize_years(annual)
    reports = {"annual": annual, "coverage": pd.DataFrame(audit),
               "skips": pd.concat(exceptions, ignore_index=True),
               "contrasts": contrasts, "leave-year-out": leave_one}
    plot_tradeoff(annual, output / "tradeoff.png")
    for name, frame in reports.items():
        frame.to_csv(output / f"{name}.csv", index=False, float_format="%.12g")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data/spy-panel"))
    parser.add_argument("--output", type=Path, default=Path("work/spy-panel"))
    parser.add_argument("--download", action="store_true")
    args = parser.parse_args()
    run(args.data, args.output, args.download)


if __name__ == "__main__":
    main()
