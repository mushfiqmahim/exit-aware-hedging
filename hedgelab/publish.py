"""Reduce local study outputs to the aggregate files committed under results/.

Several studies read vendor quote samples. Their detailed outputs stay under
``work/``: per-order cost components, nanosecond quote timestamps, venue and
condition codes, and single-quote spreads could be combined with public closing
prices to rebuild the vendor's bid and ask. The functions here keep counts,
model orders, summary statistics and coarse rounding only.

Run after the studies have written their local outputs::

    python -m hedgelab.publish --work work --results results
"""
import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from .quote_match import digest_orders

ORDER_COLUMNS = ["date", "source", "policy", "episode", "decision", "contract", "step",
                 "shares_before", "trade", "shares_after", "capacity"]
CLOCKS = {"LEAN consolidated SPY minute quote": "15:59-16:00 minute bar",
          "Cboe DataShop underlying 15:45": "15:45 scheduled snapshot",
          "NYSE National venue BBO": "last venue quote before 16:00"}
CLOSE_TICK_DROP = ["option_half_spread_usd", "stock_half_spread_usd", "combined_half_spread_usd",
                   "candidate_combined_cost_low_usd", "candidate_combined_cost_high_usd"]
EXAMPLE_DROP = ["final_interval_gross", "two_trade_spy_cost", "pnl_after_rebalance_and_exit_costs"]


def dated_orders(orders):
    """Model orders and size flags for each quote-matched date, without any price or cost."""
    frame = orders[ORDER_COLUMNS].copy()
    frame.insert(2, "reference_clock", frame.source.map(CLOCKS))
    if frame.reference_clock.isna().any():
        raise ValueError("Unknown quote source")
    return frame


def order_digests(orders):
    """SHA-256 of the frozen 2013 orders, which the published order list reproduces."""
    years = pd.to_datetime(orders.date).dt.year
    return {"2013": digest_orders(orders.loc[years.eq(2013)])}


def tick_age_summary(ticks):
    """One row: how old the final bid and ask updates were, without venue or condition codes."""
    ages = pd.concat([ticks.bid_ms_before_close, ticks.ask_ms_before_close])
    conditions = pd.concat([ticks.bid_condition_code, ticks.ask_condition_code]).astype(str)
    return pd.DataFrame([dict(
        first_date=ticks.date.min(), last_date=ticks.date.max(), dates=len(ticks),
        sides=len(ages), min_ms_before_close=int(ages.min()),
        median_ms_before_close=float(ages.median()), max_ms_before_close=int(ages.max()),
        sides_regular_condition=int(conditions.eq("1").sum()),
        dates_bid_ask_venues_differ=int(ticks.bid_venue_code.ne(ticks.ask_venue_code).sum()))])


def nyse_profile(profile):
    """Per-date message counts, quote age in whole milliseconds and quoted spread in cents."""
    return pd.DataFrame(dict(date=profile.date,
                             age_ms=np.round(profile.age_ns / 1e6).astype(int),
                             quote_messages=profile.quote_messages,
                             status_messages=profile.status_messages,
                             quoted_spread_cents=np.round(profile.quoted_spread_cents).astype(int)))


def rounded(frame, decimals=2, exclude=()):
    """Round every float column except those listed."""
    frame = frame.copy()
    for column in frame.select_dtypes("float").columns.difference(list(exclude)):
        frame[column] = frame[column].round(decimals)
    return frame


def close_minus_one(last):
    """Timing and validity flags at 15:59, without spread or crossing-cost columns."""
    return last.drop(columns=[c for c in CLOSE_TICK_DROP if c in last])


def horizon_example(example):
    """Policy decisions in the final-night example, without the P&L columns that solve for quotes."""
    return example.drop(columns=[c for c in EXAMPLE_DROP if c in example])


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--work", type=Path, default=Path("work"))
    parser.add_argument("--results", type=Path, default=Path("results"))
    args = parser.parse_args()
    work, results = args.work, args.results

    def emit(name, frame, **options):
        path = results / name
        path.parent.mkdir(parents=True, exist_ok=True)
        frame.to_csv(path, index=False, **options)
        print(path)

    def local(name):
        path = work / name
        return pd.read_csv(path) if path.exists() else None

    orders = local("quote-match/dated-orders.csv")
    if orders is not None:
        emit("quote-match/dated-orders.csv", dated_orders(orders))
        for year, digest in order_digests(orders).items():
            (results / f"quote-match/order-digest-{year}.txt").write_text(digest + "\n")
    ticks = local("spy-tick-age.csv")
    if ticks is not None:
        emit("spy-tick-age-summary.csv", tick_age_summary(ticks))
    profile = local("nyse-national-spy-profile.csv")
    if profile is not None:
        emit("nyse-national-spy-profile.csv", nyse_profile(profile))
    quote_profile = local("spy-quote-profile.csv")
    if quote_profile is not None:
        emit("spy-quote-profile.csv", rounded(quote_profile))
    snapshot = local("spx-snapshot.csv")
    if snapshot is not None:
        emit("spx-snapshot.csv", rounded(snapshot))
    last = local("public-tick/close-minus-one.csv")
    if last is not None:
        emit("public-tick/close-minus-one.csv", close_minus_one(last))
    example = local("horizon/horizon-example.csv")
    if example is not None:
        emit("horizon-example.csv", horizon_example(example), float_format="%.12g")


if __name__ == "__main__":
    main()
