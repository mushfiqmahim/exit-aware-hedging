import unittest

import pandas as pd

from hedgelab.fee_replay import crossings


class FeeCrossingTests(unittest.TestCase):
    def summary(self, other_intervals=100):
        return pd.DataFrame({"sample": ["S", "S"], "policy": ["five-night", "one-step"],
                             "intervals": [100, other_intervals], "daily_error": [10.0, 20.0],
                             "turnover_usd": [2e6, 1e6]})

    def test_break_even_fee_where_extra_turnover_cancels_risk_reduction(self):
        row = crossings(self.summary()).iloc[0]
        # Risk: 0.0001 * (10^2 - 20^2) / 2; cost: $1e6 extra turnover at 1 bp over 100 intervals.
        self.assertAlmostEqual(row.risk_difference_usd, -0.015)
        self.assertAlmostEqual(row.cost_difference_usd_per_bp, 1.0)
        self.assertAlmostEqual(row.difference_at_one_bp, 0.985)
        self.assertAlmostEqual(row.positive_crossing_bp, 0.015)

    def test_rejects_unequal_interval_counts(self):
        with self.assertRaisesRegex(ValueError, "same interval count"):
            crossings(self.summary(other_intervals=99))


if __name__ == "__main__":
    unittest.main()
