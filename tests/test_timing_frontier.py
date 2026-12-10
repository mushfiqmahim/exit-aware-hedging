import unittest
from pathlib import Path

import numpy as np
import pandas as pd

from hedgelab.timing_frontier import frontier


class FrontierTest(unittest.TestCase):
    def test_shared_fee_adjusted_reference_at_reversal(self):
        dates = pd.to_datetime(["2022-09-01", "2022-09-02"])
        common = pd.DataFrame({"episode": dates[0], "date": dates, "step": [0, 1],
                               "contract": "test"})
        a = common.assign(trade=[1, -1], net=[6, 1])
        b = common.assign(trade=[0, 0], net=[0, 0])
        inside = pd.DataFrame({"close": 100., "low": 99., "high": 101.}, index=dates)
        wide = inside.assign(low=95., high=105.)
        curve = frontier({1: inside, 2: wide}, {"five-night": a, "one-step": a, "daily-delta": b})
        np.testing.assert_allclose(curve.loc[curve.comparator.eq("one-step"), ["common_min", "common_max"]], 0)
        np.testing.assert_allclose(curve.loc[curve.comparator.eq("daily-delta"), "common_min"], [5., -3.])

    def test_archived_curve_matches_independent_fixed_window_calculation(self):
        root = Path(__file__).resolve().parents[1] / "results"
        curve = pd.read_csv(root / "timing-frontier/curve.csv")
        fixed = pd.read_csv(root / "paired-timing-bounds/summary.csv")
        self.assertEqual(set(curve.minutes), set(range(1, 211)))
        self.assertEqual(len(curve), 420)
        merged = fixed.merge(curve, on=["comparator", "minutes"], validate="one_to_one")
        self.assertEqual(len(merged), 6)
        for field in ("common_min", "common_max", "original_gap"):
            np.testing.assert_allclose(merged[field+"_x"], merged[field+"_y"], rtol=0, atol=1e-7)


if __name__ == "__main__":
    unittest.main()
