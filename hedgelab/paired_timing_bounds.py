"""Sharp P&L-gap bounds when both hedge policies use a common daily price."""
import argparse
from pathlib import Path
from zipfile import ZipFile

import numpy as np
import pandas as pd

from .data import archive, unique_index
from .horizon_study import COST_BPS
from .timing_replay import price_references, reconcile_cash, replay

WINDOWS = (1, 5, 15)
FEE = COST_BPS / 10000


def minute_envelopes(minutes, days, calendar, windows=WINDOWS):
    """Final regular-session windows, using unadjusted trade highs and lows."""
    # The replay's clock audit checks all session labels and exact regular minute starts.
    reference = price_references(minutes, days, calendar)
    indexed = unique_index(minutes, "timestamp")
    closes = calendar.close.dt.tz_convert("America/New_York").dt.tz_localize(None)
    windows = set(windows)
    if not windows or any(not isinstance(w, (int, np.integer)) or w < 1 for w in windows):
        raise ValueError("Expected positive whole-minute windows")
    lows = np.full(len(days), np.inf)
    highs = np.full(len(days), -np.inf)
    envelopes = {}
    for lag in range(1, max(windows) + 1):
        which = pd.DatetimeIndex(closes - pd.Timedelta(minutes=lag))
        bar = indexed.reindex(which)
        values = bar[["low", "open", "close", "high", "volume", "transactions"]]
        if (not np.isfinite(values).all().all() or not bar.session.eq("reg").all()
                or not (values > 0).all().all() or (bar.low > bar[["open", "close"]].min(axis=1)).any()
                or (bar.high < bar[["open", "close"]].max(axis=1)).any()):
            raise ValueError(f"Invalid or missing regular minute at close minus {lag} minutes")
        lows = np.minimum(lows, bar.low.to_numpy())
        highs = np.maximum(highs, bar.high.to_numpy())
        if lag in windows:
            envelopes[lag] = pd.DataFrame({"close": reference["daily-close"],
                                           "low": lows, "high": highs},
                                          index=days.index)
    return envelopes


def cash_slope(orders, fee_rate):
    """One-dollar increase in trade price changes cash by this many dollars."""
    return -orders - fee_rate * np.abs(orders)


def price_box(slope, low_offset, high_offset):
    at_low, at_high = slope * low_offset, slope * high_offset
    return np.minimum(at_low, at_high), np.maximum(at_low, at_high)


def paired_deltas(q_a, q_b, close, low, high, fee_rate=FEE):
    """Per-day changes vs the original daily close under common/independent prices."""
    q_a, q_b, close, low, high = (np.asarray(x, dtype=float) for x in (q_a, q_b, close, low, high))
    if (len({x.shape for x in (q_a, q_b, close, low, high)}) != 1
            or not np.isfinite([q_a, q_b, close, low, high]).all() or (low > high).any()
            or (low <= 0).any() or (close <= 0).any() or not np.isfinite(fee_rate) or fee_rate < 0):
        raise ValueError("Expected aligned orders, finite prices, ordered positive ranges and valid fee")
    s_a, s_b = cash_slope(q_a, fee_rate), cash_slope(q_b, fee_rate)
    lo, hi = low - close, high - close
    common_min, common_max = price_box(s_a - s_b, lo, hi)
    a_min, a_max = price_box(s_a, lo, hi)
    b_min, b_max = price_box(s_b, lo, hi)
    return pd.DataFrame({"common_min_change": common_min, "common_max_change": common_max,
                         "independent_min_change": a_min - b_max, "independent_max_change": a_max - b_min})


def gap_case(day):
    def bounds(key):
        return day.original_gap.sum() + day[key].sum()
    original = day.original_gap.sum()
    lower, upper = bounds("common_min_change"), bounds("common_max_change")
    independent_low, independent_high = bounds("independent_min_change"), bounds("independent_max_change")
    if lower < independent_low - 1e-8 or upper > independent_high + 1e-8 or lower > upper + 1e-8:
        raise ArithmeticError("Common-price box must be contained in independent-price box")
    return dict(sessions=len(day), original_gap=original, common_min=lower, common_max=upper,
                independent_min=independent_low, independent_max=independent_high,
                common_width=upper - lower, independent_width=independent_high - independent_low,
                zero_in_common=bool(lower <= 0 <= upper), zero_in_independent=bool(independent_low <= 0 <= independent_high),
                close_outside_days=int(day.close_outside.sum()),
                close_outside_price_sensitive_days=int((day.close_outside & day.sensitive).sum()))


def compare(candidate, comparator, prices):
    keys = ["episode", "date", "step", "contract"]
    if (not candidate[keys].reset_index(drop=True).equals(comparator[keys].reset_index(drop=True)) or candidate.date.duplicated().any()
            or candidate.empty):
        raise ValueError("Expected identical, unique dated option positions")
    prices = prices.loc[pd.to_datetime(candidate.date)]
    a, b = candidate.trade.to_numpy(), comparator.trade.to_numpy()
    day = paired_deltas(a, b, prices.close, prices.low, prices.high)
    day["episode"] = candidate.episode.to_numpy()
    day["original_gap"] = candidate.net.to_numpy() - comparator.net.to_numpy()
    day["close_outside"] = (~prices.close.between(prices.low, prices.high)).to_numpy()
    day["sensitive"] = cash_slope(a, FEE) != cash_slope(b, FEE)
    grouped = pd.DataFrame([dict(episode=entry, **gap_case(frame))
                            for entry, frame in day.groupby("episode")])
    total = gap_case(day)
    total["episodes"] = len(grouped)
    total["episodes_including_zero"] = int(grouped.zero_in_common.sum())
    # Different episodes use disjoint execution dates; their extrema are jointly attainable.
    for column in ("common_min", "common_max", "independent_min", "independent_max"):
        if not np.isclose(total[column], grouped[column].sum(), rtol=0, atol=1e-8):
            raise ArithmeticError("Episode and aggregate bounds disagree")
    return total, grouped


def load_study(directory, baseline, horizons, download=False, windows=WINDOWS):
    """Load verified transaction ranges and the three reconciled original books."""
    import exchange_calendars as xcals

    with ZipFile(archive(directory, "stocks", download)) as z:
        minutes = pd.read_csv(z.open("minute_by_symbol/SPY_minute.csv"), parse_dates=["timestamp"],
                              usecols=["timestamp", "session", "low", "high", "open", "close", "transactions", "volume"])
        days = pd.read_csv(z.open("day_by_symbol/SPY_day.csv"), parse_dates=["date"],
                           usecols=["date", "close", "dividend"]).set_index("date")
    calendar = xcals.get_calendar("XNYS", start="2022-07-01", end="2022-12-31").schedule
    envelopes = minute_envelopes(minutes, days, calendar, windows=windows)
    baseline = pd.read_csv(baseline)
    horizons = pd.read_csv(horizons)
    books = {"daily-delta": baseline.loc[baseline.policy.eq("delta")].reset_index(drop=True)}
    for name in ("one-step", "five-night"):
        books[name] = horizons.loc[horizons.policy.eq(name)].reset_index(drop=True)
    # Verify original orders, fills and fees, plus a flat-to-flat direct cash reconciliation.
    close = days[["close"]].rename(columns={"close": "daily-close"})
    for frame in books.values():
        _, episodes = replay(frame, close)
        reconcile_cash(frame, close, days.dividend.fillna(0), episodes)
    return envelopes, books


def run(directory, baseline, horizons, output, download=False):
    envelopes, books = load_study(directory, baseline, horizons, download=download)
    totals, by_episode = [], []
    for minutes, prices in envelopes.items():
        for name in ("daily-delta", "one-step"):
            base, grouped = compare(books["five-night"], books[name], prices)
            keys = dict(minutes=minutes, candidate="five-night", comparator=name)
            totals.append(dict(**keys, **base))
            by_episode.append(grouped.assign(**keys))
    output.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(totals).to_csv(output / "summary.csv", index=False, float_format="%.12g")
    pd.concat(by_episode, ignore_index=True).to_csv(output / "episodes.csv", index=False, float_format="%.12g")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--baseline", type=Path, default=Path("work/ledger.csv"))
    parser.add_argument("--horizons", type=Path, default=Path("work/horizon/horizon-ledger.csv"))
    parser.add_argument("--output", type=Path, default=Path("work/paired-timing-bounds"))
    parser.add_argument("--download", action="store_true")
    args = parser.parse_args()
    run(args.data, args.baseline, args.horizons, args.output, args.download)


if __name__ == "__main__":
    main()
