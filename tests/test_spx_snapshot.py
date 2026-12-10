import unittest

import pandas as pd

from hedgelab.spx_snapshot import SESSION, snapshot_costs


def snapshot():
    put = dict(underlying_symbol="^SPX", root="SPX", quote_date=SESSION, option_type="P",
               strike=4000, expiration="2023-10-20", active_underlying_price_1545=4000,
               bid_1545=59, ask_1545=61, bid_size_1545=1, ask_size_1545=1,
               underlying_bid_1545=3999, underlying_ask_1545=4001,
               delta_1545=-0.50, vega_1545=4.0, implied_volatility_1545=0.20)
    spy = dict(put, underlying_symbol="SPY", root="SPY",
               underlying_bid_1545=399.99, underlying_ask_1545=400.01)
    return pd.DataFrame([put, dict(put, root="SPXW", strike=4010),
                         dict(put, strike=4020, ask_size_1545=0), spy, dict(spy, strike=4050)])


class SnapshotTests(unittest.TestCase):
    def test_two_legs_and_distinct_underlying_quote(self):
        summary = snapshot_costs(snapshot()).set_index("group").loc["selection_rule"]
        self.assertEqual(summary.contracts, 1)
        self.assertEqual(summary.spx_puts_before_price_and_size_screen, 2)
        self.assertEqual(summary.source_spy_rows, 2)
        self.assertEqual(summary.unique_spy_snapshots, 1)
        self.assertEqual(summary.median_spy_shares, 500)
        self.assertAlmostEqual(summary.median_spx_one_way_usd, 100)
        self.assertAlmostEqual(summary.median_spy_one_way_usd, 5)
        self.assertAlmostEqual(summary.median_joint_one_way_usd, 105)
        self.assertAlmostEqual(summary.median_spx_one_way_premium_bps, 10000 / 60)
        self.assertAlmostEqual(summary.spy_one_way_half_spread_bps, 0.25)
        self.assertAlmostEqual(summary.median_spy_one_bp_proxy_usd, 20)

    def test_zero_or_conflicting_spy_quote_rejected(self):
        for ask in (0, 401):
            bad = snapshot()
            bad.loc[bad.index[-1], "underlying_ask_1545"] = ask
            with self.subTest(ask=ask), self.assertRaises(ValueError):
                snapshot_costs(bad)

    def test_crossed_put_cannot_enter_candidate_set(self):
        bad = snapshot()
        bad.loc[0, "bid_1545"] = 70
        with self.assertRaisesRegex(ValueError, "No eligible contract"):
            snapshot_costs(bad)

    def test_mismatch_of_session_or_duplicate_contract_rejected(self):
        bad = snapshot()
        bad.loc[bad.index[-1], "quote_date"] = "2023-08-24"
        with self.assertRaisesRegex(ValueError, "single"):
            snapshot_costs(bad)
        bad = snapshot()
        with self.assertRaisesRegex(ValueError, "unique standard"):
            snapshot_costs(pd.concat([bad, bad.iloc[[0]]]))


if __name__ == "__main__":
    unittest.main()
