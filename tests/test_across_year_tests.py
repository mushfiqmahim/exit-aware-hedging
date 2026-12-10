"""The across-year statistics script reproduces the committed panel tables."""
import importlib.util
from pathlib import Path
import unittest

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("across_year_tests", ROOT / "tools" / "across_year_tests.py")
stats = importlib.util.module_from_spec(spec)
spec.loader.exec_module(stats)
PANEL = ROOT / "results" / "spy-panel"


class AcrossYearTests(unittest.TestCase):
    def test_exact_tests_on_small_cases(self):
        self.assertAlmostEqual(stats.t_two_sided(0.0, 8), 1.0)
        self.assertAlmostEqual(stats.t_two_sided(2.306004, 8), 0.05, places=6)
        self.assertAlmostEqual(stats.sign_test(9, 9), 2 / 512)
        self.assertAlmostEqual(stats.signed_rank(pd.Series([-1.0, -2.0, -3.0])), 0.25)
        self.assertEqual(stats.holm([0.01, 0.04, 0.03]), [0.03, 0.06, 0.06])

    def test_committed_tables_reproduce(self):
        annual = pd.read_csv(PANEL / "annual.csv")
        unhedged = pd.read_csv(PANEL / "unhedged.csv")
        for name, frame in [("across-year-tests.csv", stats.tests(annual)),
                            ("other-tests.csv", stats.other_tests(annual)),
                            ("mean-scores.csv", stats.mean_scores(annual, unhedged))]:
            committed = pd.read_csv(PANEL / name)
            pd.testing.assert_frame_equal(frame.reset_index(drop=True), committed, check_exact=False,
                                          rtol=1e-5)


if __name__ == "__main__":
    unittest.main()
