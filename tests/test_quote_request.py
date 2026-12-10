import hashlib
import unittest
from pathlib import Path

import pandas as pd

from hedgelab.paired_quotes import POLICIES
from hedgelab.quote_request import request_rows, utc_text


class RequestTests(unittest.TestCase):
    def test_checked_in_manifest_covers_all_positions_and_clock_changes(self):
        path = Path(__file__).resolve().parents[1] / "results" / "quote-request.csv"
        self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(),
                         "2278abcc78a84d674bf8b2026e9dce55d4db1bec863f82ba9842819c516657ca")
        frame = pd.read_csv(path)
        self.assertEqual(len(frame), 84)
        self.assertEqual(frame.session.nunique(), 84)
        self.assertEqual(frame.episode.nunique(), 14)
        self.assertEqual(frame.option_compact.nunique(), 14)
        self.assertTrue(frame.option_osi.str.len().eq(21).all())
        self.assertTrue(frame.option_osi.str.replace(" ", "", regex=False).eq(frame.option_compact).all())
        self.assertTrue((frame.selected_on < frame.episode).all())
        self.assertTrue((frame.signal_on < frame.session).all())
        self.assertTrue((frame.groupby("episode").option_compact.nunique() == 1).all())
        self.assertTrue(frame.equity_symbol.eq("SPY").all())
        clocks = frame.set_index("session").cutoff_utc
        self.assertEqual(clocks["2022-11-04"], "2022-11-04T19:59:00Z")
        self.assertEqual(clocks["2022-11-07"], "2022-11-07T20:59:00Z")
        self.assertEqual(clocks["2022-11-25"], "2022-11-25T17:59:00Z")
        self.assertEqual(frame.option_order_contracts.value_counts().to_dict(), {0: 56, -1: 14, 1: 14})

    def test_previous_session_decisions_and_capacity_across_alternative_books(self):
        dates = pd.bdate_range("2022-09-12", periods=7)
        opens = dates.tz_localize("America/New_York") + pd.Timedelta(hours=9, minutes=30)
        schedule = pd.DataFrame({"open": opens, "close": opens + pd.Timedelta(hours=6, minutes=30)},
                                index=dates)
        rows = []
        for i, policy in enumerate(POLICIES):
            for step, day in enumerate(dates[1:]):
                rows.append(dict(policy=policy, date=day, decision=dates[step], step=step,
                                 episode=dates[1], contract="SPX221021P03955000", trade=i - 1))
        books = pd.DataFrame(rows)
        requests = request_rows(books, schedule)
        self.assertEqual(len(requests), 6)
        self.assertTrue(requests.max_spy_sell_shares.eq(1).all())
        self.assertTrue(requests.max_spy_buy_shares.eq(2).all())
        same_day_signal = books.copy()
        same_day_signal.loc[same_day_signal.step == 0, "decision"] = dates[1]
        with self.assertRaisesRegex(ValueError, "previous-session"):
            request_rows(same_day_signal, schedule)
        books.loc[0, "contract"] = "SPX221021P04000000"
        with self.assertRaisesRegex(ValueError, "identical session and contract"):
            request_rows(books, schedule)

    def test_utc_text_requires_aware_timestamps(self):
        self.assertEqual(utc_text(pd.Timestamp("2024-03-01 15:59", tz="America/New_York")),
                         "2024-03-01T20:59:00Z")
        with self.assertRaisesRegex(ValueError, "timezone-aware"):
            utc_text(pd.Timestamp("2024-03-01 15:59"))
