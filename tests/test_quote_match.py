"""Economic and coverage checks for trade-date quote matching."""
import unittest

import numpy as np
import pandas as pd

from hedgelab.quote_match import digest_orders, full_episode, match_orders


def fixture():
    dates = pd.bdate_range("2013-10-04", periods=6)
    trade = np.array([-3, 0, -1, 2, 0, 2])
    before = trade.cumsum() - trade
    close = np.array([100, 103, 102, 104, 105, 106.0])
    dividend = np.array([0, 0, 0.50, 0, 0, 0.0])
    quote = pd.DataFrame(dict(date=dates, source="fixture", bar_start_et="15:59:00",
                              bar_end_et="16:00:00", bid=close + 0.06, ask=close + 0.10,
                              bid_shares=10, ask_shares=10))
    fee = abs(trade) * close / 10000
    option = np.array([800, 0, 0, 0, 0, -710])
    gross = before * (np.diff(close, prepend=close[0]) + dividend)
    ledger = pd.DataFrame(dict(date=dates, policy="daily-delta", episode=dates[0],
                               decision=dates - pd.Timedelta(days=1), step=range(6), contract="p",
                               shares_before=before, shares_after=before+trade, trade=trade, reference_close=close, dividend=dividend,
                               spy_cost=fee, option_fill=[8, np.nan, np.nan, np.nan, np.nan, 7.10],
                               net=gross + option - fee))
    return ledger, quote


class MatchTests(unittest.TestCase):
    def test_full_quote_cash_and_direction(self):
        ledger, quotes = fixture()
        matched = match_orders(ledger, quotes)
        summary = full_episode(matched, "fixture").iloc[0]
        self.assertEqual(summary.orders, 4)
        self.assertAlmostEqual(summary.halfspread_usd, 8 * 0.02)
        self.assertAlmostEqual(summary.timing_usd, 0)  # same midpoint shift for every trade
        self.assertAlmostEqual(summary.net_change_usd, ledger.spy_cost.sum() - 0.16)
        self.assertListEqual(matched.capacity.tolist(), ["size covers order", "hold",
                             "size covers order", "size covers order", "hold", "size covers order"])

    def test_missing_dates_and_one_sided_capacity(self):
        ledger, quotes = fixture()
        quotes.loc[0, "bid_shares"] = 2
        quotes.loc[5, "ask_shares"] = np.nan
        off = quotes.iloc[[0]].assign(date=pd.Timestamp("2023-10-02"))
        out = match_orders(ledger, pd.concat([quotes, off], ignore_index=True))
        self.assertEqual(out.iloc[0].capacity, "insufficient size")
        self.assertTrue(np.isnan(out.iloc[0].net_change_usd))
        self.assertEqual(out.iloc[5].capacity, "unknown")
        self.assertEqual(out.iloc[-1].capacity, "off schedule")
        with self.assertRaises(ValueError):
            full_episode(out, "fixture")

    def test_other_venue_snapshot_does_not_enter_primary_cash(self):
        ledger, quotes = fixture()
        extra = quotes.iloc[[2]].assign(source="other venue", bid=90, ask=91)
        off = quotes.iloc[[1]].assign(date=pd.Timestamp("2013-10-14"))
        both = match_orders(ledger, pd.concat([quotes, extra, off], ignore_index=True))
        self.assertEqual(len(both), 8)
        base = full_episode(match_orders(ledger, quotes), "fixture")
        pd.testing.assert_frame_equal(full_episode(both, "fixture"), base)
        with self.assertRaises(ValueError):
            full_episode(both, "other venue")

    def test_order_digest_excludes_subsequent_quote_prices(self):
        ledger, _ = fixture()
        self.assertEqual(digest_orders(ledger), digest_orders(ledger.assign(reference_close=0)))
        self.assertNotEqual(digest_orders(ledger), digest_orders(ledger.assign(trade=0)))
