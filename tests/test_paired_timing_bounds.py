import unittest
from itertools import product

import numpy as np
import pandas as pd

from hedgelab.paired_timing_bounds import compare, minute_envelopes, paired_deltas


class PairedTimingBoundsTests(unittest.TestCase):
    def test_common_and_independent_extrema_match_direct_trade_cash(self):
        close = np.array([100., 99., 101.])
        low, high = close - [1., 3., 4.], close + [2., 4., 1.]
        q_a, q_b = np.array([-4., 3., 1.]), np.array([-2., -1., 3.])
        fee = .03
        def cash(q, prices):
            return np.sum(-q * prices - fee * np.abs(q) * prices)
        paths = [np.array(chosen) for chosen in product(*zip(low, high))]
        base = cash(q_a, close) - cash(q_b, close)
        shared = [cash(q_a, p) - cash(q_b, p) - base for p in paths]
        separate = [cash(q_a, a) - cash(q_b, b) - base for a, b in product(paths, repeat=2)]
        out = paired_deltas(q_a, q_b, close, low, high, fee).sum()
        np.testing.assert_allclose(out, [min(shared), max(shared), min(separate), max(separate)])
        self.assertGreater(min(shared), min(separate))
        self.assertLess(max(shared), max(separate))

    def test_daily_close_outside_window_need_not_be_in_bounds(self):
        out = paired_deltas([1], [0], [100.], [98.], [99.]).iloc[0]
        self.assertAlmostEqual(out.common_min_change, 1.0001)
        self.assertAlmostEqual(out.common_max_change, 2.0002)
        self.assertAlmostEqual(out.common_min_change, out.independent_min_change)

    def test_identical_books_cancel_exactly_on_shared_prices(self):
        q = np.array([-2, 0, 2])
        out = paired_deltas(q, q, [100]*3, [99]*3, [102]*3).sum()
        self.assertEqual(out.common_min_change, 0)
        self.assertEqual(out.common_max_change, 0)
        self.assertGreater(out.independent_max_change, 0)
        self.assertLess(out.independent_min_change, 0)

    def test_episodes_add_with_original_signed_net_gap(self):
        dates = pd.bdate_range("2022-09-01", periods=4)
        a = pd.DataFrame(dict(episode=["first", "first", "second", "second"], date=dates,
                              step=[0, 1]*2, contract=["P"]*4, trade=[-1, 1, -3, 3],
                              net=[2., 3., -2., 2.]))
        b = a.assign(trade=[-2, 2, -2, 2], net=0.).set_axis([8, 7, 6, 5])
        # A zero-width range reproduces the daily-close P&L difference exactly.
        p = pd.DataFrame(dict(close=100., low=100., high=100.), index=dates)
        total, groups = compare(a, b, p)
        for endpoint in ["common_min", "common_max", "independent_min", "independent_max"]:
            self.assertEqual(total[endpoint], 5.)
            self.assertEqual(groups[endpoint].tolist(), [5., 0.])
        with self.assertRaisesRegex(ValueError, "identical"):
            compare(a, b.iloc[::-1], p)

    def test_window_extremes_follow_regular_close_including_half_day(self):
        days = pd.to_datetime(["2022-09-01", "2022-11-25"])
        calendar = pd.DataFrame({
            "open": pd.to_datetime(["2022-09-01 13:30Z", "2022-11-25 14:30Z"]),
            "close": pd.to_datetime(["2022-09-01 20:00Z", "2022-11-25 18:00Z"]),
        }, index=days)
        records = []
        for close in pd.to_datetime(["2022-09-01 16:00", "2022-11-25 13:00"]):
            for lag in range(16):
                records.append(dict(timestamp=close - pd.Timedelta(minutes=lag),
                                    session="reg" if lag else "post", open=100., close=100.,
                                    low=100.-lag if lag else 1., high=100.+lag if lag else 999.,
                                    volume=1, transactions=1))
        bars = pd.DataFrame(records)
        daily = pd.DataFrame({"close": [99., 101.]}, index=days)
        for window, prices in minute_envelopes(bars, daily, calendar).items():
            np.testing.assert_array_equal(prices.low, [100-window]*2)
            np.testing.assert_array_equal(prices.high, [100+window]*2)
            np.testing.assert_array_equal(prices.close, daily.close)
        with self.assertRaisesRegex(ValueError, "missing regular minute"):
            minute_envelopes(bars.drop(index=7), daily, calendar)


if __name__ == "__main__":
    unittest.main()
