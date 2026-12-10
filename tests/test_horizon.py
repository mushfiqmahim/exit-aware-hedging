"""Independent small-tree oracles for the liquidation-aware hedges."""
from functools import lru_cache
import unittest

import numpy as np

from hedgelab.horizon import continuation_check, dynamic_hedge, final_night
from hedgelab.model import cost_aware


class HorizonTests(unittest.TestCase):
    def test_last_trade_asymmetry(self):
        # $1 of marginal cost and 0.1 tracking curvature give a 20-share
        # outward buffer. Reducing an existing short is unaffected by fees.
        self.assertEqual(final_night(-450, -500, 1, 1, 0.1), -450)
        self.assertEqual(final_night(-550, -500, 1, 1, 0.1), -530)
        self.assertEqual(cost_aware(-450, -500, 1, 1, 0.1), -460)
        self.assertEqual(cost_aware(-550, -500, 1, 1, 0.1), -540)

    def test_final_night_matches_integer_oracle(self):
        rng = np.random.default_rng(131)
        for _ in range(250):
            previous = int(rng.integers(-12, 13))
            target = rng.uniform(-18, 18)
            cost = rng.uniform(0, 3)
            variance = rng.uniform(0.5, 4)
            def loss(n):
                return 0.2 * variance / 2 * (n - target) ** 2 + cost * (
                    abs(n - previous) + abs(n))
            expected = min(range(-25, 26), key=loss)
            self.assertEqual(final_night(target, previous, variance, cost, 0.2), expected)
            self.assertEqual(dynamic_hedge(target, previous, variance, cost, 0.2, 1, 3), expected)

    def test_dynamic_actions_against_exhaustive_trees(self):
        rng = np.random.default_rng(201)
        # Enumerate all actions at each node. Check objective values because
        # several actions can be equally good under the simulated parameters.
        for nights in (2, 3, 5):
            for _ in range(8):
                target = float(rng.uniform(-2, 2))
                previous = int(rng.integers(-3, 4))
                step = rng.uniform(0, 1.1)
                cost = rng.uniform(0, 1.4)
                curvature = rng.uniform(0.1, 1.5)
                candidates = range(-9, 10)

                @lru_cache(None)
                def future(depth, ups, prior):
                    if depth == nights:
                        return cost * abs(prior)
                    return min(value(depth, ups, prior, n) for n in candidates)

                def value(depth, ups, prior, n):
                    center = target + (2 * ups - depth) * step
                    expected = (future(depth + 1, ups, n) + future(depth + 1, ups + 1, n)) / 2
                    return cost * abs(n - prior) + curvature / 2 * (n - center) ** 2 + expected

                hedge = dynamic_hedge(target, previous, curvature, cost, 1, nights, step)
                self.assertAlmostEqual(value(0, 0, previous, hedge), future(0, 0, previous))

    def test_boundary_cases(self):
        for nights in range(1, 6):
            self.assertEqual(dynamic_hedge(-3.2, -5, 1, 0, 1, nights, 1.2), -3)
            self.assertEqual(dynamic_hedge(0, 0, 1, 3, 1, nights, 0), 0)
        self.assertEqual(final_night(1.5, 0, 1, 0, 1), 1)
        self.assertEqual(final_night(-1.5, 0, 1, 0, 1), -2)

    def test_opposite_child_trades_cancel_future_marginal_cost(self):
        for nights in (2, 3, 5):
            check = continuation_check(-5, -5, 1, 1, 1, nights, 5)
            self.assertTrue(check["shock_certificate"])
            self.assertTrue(check["flat"])
            self.assertTrue(check["strict_optimum"])
            self.assertEqual(check["neighbor_count"], 2)
        # A tie fails the sufficient strict inequality.
        self.assertFalse(continuation_check(-5, -5, 1, 1, 1, 2, 2.5)["shock_certificate"])
        step = np.nextafter(2.5, np.inf)
        self.assertTrue(continuation_check(-5, -5, 1, 1, 1, 2, step)["shock_certificate"])

    def test_certificate_handles_boundaries_and_genuine_policy_differences(self):
        edge = continuation_check(0, -5, 1, 0.01, 1, 3, 0)
        self.assertEqual(edge["neighbor_count"], 1)
        self.assertFalse(edge["flat"])
        self.assertTrue(edge["strict_optimum"])
        singleton = continuation_check(0, 0, 1, 1, 1, 3, 0)
        self.assertEqual(singleton["neighbor_count"], 0)
        self.assertTrue(singleton["strict_optimum"])
        changed = continuation_check(-5, -10, 1, 1, 1, 3, 0)
        self.assertLess(changed["min_total_margin"], 0)
        self.assertFalse(changed["flat"])
        self.assertFalse(changed["shock_certificate"])

    def test_invalid_model_inputs(self):
        for target, prev, var, cost, risk, nights, step in [
                (float("nan"), 0, 1, 1, 1, 2, 1), (1, 0, 0, 1, 1, 2, 1),
                (1, 0.5, 1, 1, 1, 1, 1), (1, 0, 1, -1, 1, 2, 1),
                (1, 0, 1, 1, 0, 1, 0), (1, 0, 1, 1, 1, 0, 1),
                (1, 0, 1, 1, 1, 2, -1)]:
            with self.assertRaises(ValueError):
                dynamic_hedge(target, prev, var, cost, risk, nights, step)


if __name__ == "__main__":
    unittest.main()
