import unittest

import pandas as pd

from hedgelab.theta_identity import parity_profile


class IdentityTests(unittest.TestCase):
    def test_requires_both_legs_to_trade_in_same_minute_and_contract(self):
        times = ["2025-08-19T10:00:00", "2025-08-19T10:01:00", "2025-08-19T16:00:00"]
        stock = pd.DataFrame({"timestamp": times, "close": [641.0, 641.0, 641.0], "volume": [4, 2, 3]})
        rows = [(t, side, 2.5 if side == "CALL" else 1.25, 0 if t == times[1] and side == "PUT" else 1)
                for t in times for side in ("CALL", "PUT")]
        options = pd.DataFrame(rows, columns=["timestamp", "right", "close", "volume"])
        options = options.assign(symbol="SPY", expiration="2025-08-19", strike=640)
        other_strike = options.loc[[3]].assign(strike=645, volume=1)
        summary = parity_profile(stock, pd.concat([options, other_strike])).iloc[0]
        self.assertEqual((summary.stock_minutes, summary.matched_minutes), (2, 1))
        self.assertEqual(summary.median_abs_gap_usd, 0.25)
