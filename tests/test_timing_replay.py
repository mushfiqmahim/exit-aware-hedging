import unittest

import numpy as np
import pandas as pd

from hedgelab.timing_replay import price_references, reconcile_cash, replay


class TimingReplayTests(unittest.TestCase):
    def test_dst_and_early_close_choose_exact_regular_bars(self):
        days = pd.to_datetime(["2022-09-01", "2022-11-25"])
        calendar = pd.DataFrame({
            "open": pd.to_datetime(["2022-09-01 13:30Z", "2022-11-25 14:30Z"]),
            "close": pd.to_datetime(["2022-09-01 20:00Z", "2022-11-25 18:00Z"]),
        }, index=days)
        ending = pd.to_datetime(["2022-09-01 16:00", "2022-11-25 13:00"])
        records = []
        for close in ending:
            for delta in (15, 5, 1, 0):
                records.append(dict(timestamp=close - pd.Timedelta(minutes=delta),
                                    session="reg" if delta else "post", open=100. + delta,
                                    close=99. + delta, transactions=1, volume=10))
        bars = pd.DataFrame(records)
        closes = pd.DataFrame({"close": [100., 100.]}, index=days)
        result = price_references(bars, closes, calendar)
        np.testing.assert_array_equal(result["1m-open"], [101, 101])
        np.testing.assert_array_equal(result["last-reg-close"], [100, 100])
        with self.assertRaisesRegex(ValueError, "Missing or invalid"):
            price_references(bars.drop(index=2), closes, calendar)

    def test_cash_timing_and_fee_signed_on_closed_book(self):
        dates = pd.bdate_range("2022-09-01", periods=6)
        trades = np.array([-2, 0, 0, 0, 0, 2])
        delta = np.array([-1, 0, 0, 0, 0, 2])
        shares = np.cumsum(trades)
        base = pd.Series(100., index=dates)
        prices = pd.DataFrame({"daily-close": base, "bar": base + delta})
        costs = abs(trades) * 100 / 10000
        ledger = pd.DataFrame(dict(date=dates, decision=dates - pd.Timedelta(days=1),
                                   episode="episode", step=np.arange(6), trade=trades,
                                   shares_before=shares-trades, shares_after=shares,
                                   spy_fill=np.where(trades, 100, np.nan), spy_cost=costs,
                                   net=-costs, gross=0.))
        summary, episodes = replay(ledger, prices)
        result = summary.set_index("reference").loc["bar"]
        self.assertEqual(result.timing_cost, 6.)
        self.assertAlmostEqual(result.fee_change, .0002)
        self.assertAlmostEqual(result.net_change, -6.0002)
        self.assertAlmostEqual(episodes.iloc[-1].replay_net, -6.0402)
        self.assertAlmostEqual(result.error, np.std([-2, 0, 0, 0, -4], ddof=1))
        ledger["option_fill"] = [1., np.nan, np.nan, np.nan, np.nan, 1.]
        dividends = pd.Series(0., index=dates)
        reconcile_cash(ledger, prices, dividends, episodes)
        dividends.iloc[1] = 1.
        with self.assertRaisesRegex(ValueError, "cash and marked P&L disagree"):
            reconcile_cash(ledger, prices, dividends, episodes)


if __name__ == "__main__":
    unittest.main()
