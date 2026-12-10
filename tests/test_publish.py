"""Published result files keep counts and model orders but no quote-level prices."""
from pathlib import Path
import unittest

import pandas as pd

from hedgelab.publish import (close_minus_one, dated_orders, horizon_example, nyse_profile,
                              order_digests, rounded, tick_age_summary)
from hedgelab.quote_match import digest_orders

RESULTS = Path(__file__).resolve().parents[1] / "results"


class PublishTests(unittest.TestCase):
    def test_dated_orders_drop_prices_and_keep_the_digest(self):
        orders = pd.DataFrame(dict(
            date=["2013-10-04", "2023-10-03"], source=["LEAN consolidated SPY minute quote",
                                                       "NYSE National venue BBO"],
            bar_start_et=["15:59:00", "15:59:59.999000001"], bar_end_et=["16:00:00", "x"],
            policy="daily-delta", episode="2013-10-04", decision="2013-10-03", contract="p",
            step=0, shares_before=0, trade=[-51, 51], shares_after=[-51, 0],
            capacity="size covers order", timing_usd=0.5, halfspread_usd=0.25,
            modeled_spy_cost=0.86, net_change_usd=-0.1, age_ns=[None, 999999]))
        public = dated_orders(orders)
        for column in ["bar_start_et", "timing_usd", "halfspread_usd", "modeled_spy_cost",
                       "net_change_usd", "age_ns"]:
            self.assertNotIn(column, public)
        self.assertEqual(public.reference_clock.tolist(),
                         ["15:59-16:00 minute bar", "last venue quote before 16:00"])
        self.assertEqual(order_digests(public)["2013"], order_digests(orders)["2013"])

    def test_unknown_quote_source_is_rejected(self):
        orders = pd.DataFrame({c: ["x"] for c in ["date", "source", "policy", "episode", "decision",
                                                   "contract", "step", "shares_before", "trade",
                                                   "shares_after", "capacity"]})
        with self.assertRaises(ValueError):
            dated_orders(orders)

    def test_tick_summary_has_no_venue_or_condition_codes(self):
        ticks = pd.DataFrame(dict(date=["2013-10-07", "2013-10-08"], bid_ms_before_close=[4, 20],
                                  bid_venue_code=["P", "Q"], bid_condition_code=[1, 1],
                                  ask_ms_before_close=[6, 2], ask_venue_code=["P", "Z"],
                                  ask_condition_code=[1, 2]))
        row = tick_age_summary(ticks).iloc[0]
        self.assertEqual((row.dates, row.sides, row.min_ms_before_close, row.max_ms_before_close),
                         (2, 4, 2, 20))
        self.assertEqual((row.sides_regular_condition, row.dates_bid_ask_venues_differ), (3, 1))
        self.assertFalse(any("venue_code" in c or "condition_code" in c for c in row.index))

    def test_nyse_profile_rounds_age_to_milliseconds(self):
        profile = pd.DataFrame(dict(date=["2023-10-02"], age_ns=[12_345_678], quote_messages=[3],
                                    status_messages=[6], half_spread_bp=[1.0],
                                    quoted_spread_cents=[7.0000001]))
        row = nyse_profile(profile).iloc[0]
        self.assertEqual((row.age_ms, row.quoted_spread_cents), (12, 7))
        self.assertNotIn("half_spread_bp", row.index)

    def test_rounding_and_column_drops(self):
        frame = rounded(pd.DataFrame(dict(a=[0.123456], n=[3])))
        self.assertEqual(frame.a.iloc[0], 0.12)
        last = close_minus_one(pd.DataFrame(dict(valid=[False], option_half_spread_usd=[1.0])))
        self.assertEqual(list(last), ["valid"])
        example = horizon_example(pd.DataFrame(dict(trade=[1], final_interval_gross=[2.0],
                                                    two_trade_spy_cost=[3.0],
                                                    pnl_after_rebalance_and_exit_costs=[4.0])))
        self.assertEqual(list(example), ["trade"])

    def test_committed_order_list_reproduces_the_published_2013_digest(self):
        orders = pd.read_csv(RESULTS / "quote-match/dated-orders.csv")
        published = (RESULTS / "quote-match/order-digest-2013.txt").read_text().strip()
        self.assertEqual(digest_orders(orders.loc[orders.date.str.startswith("2013")]), published)


if __name__ == "__main__":
    unittest.main()
