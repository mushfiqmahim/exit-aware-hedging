"""Economic invariants for the integer-share, finite-horizon decision rule."""
import unittest

from hedgelab.horizon import dynamic_hedge


class LiquidationPropertyTests(unittest.TestCase):
    def test_constant_target_has_a_stationary_optimum(self):
        # Every path via h incurs at least |h-previous|+|h| shares. Averaging
        # that inequality over all nights and adding the tracking losses gives
        # the best stationary path as a lower bound. Holding its hedge attains it.
        for target, previous in [(-6.14, 0), (4.28, -7), (-2.73, -8), (7.64, 3)]:
            for nights in range(1, 6):
                with self.subTest(target=target, previous=previous, nights=nights):
                    def stationary_loss(h):
                        return nights * 0.23 * (h - target) ** 2 + 1.31 * (
                            abs(h - previous) + abs(h))
                    best = min(range(-12, 13), key=stationary_loss)
                    answer = dynamic_hedge(target, previous, 2.3, 1.31, 0.2, nights, 0)
                    self.assertAlmostEqual(stationary_loss(answer), stationary_loss(best))

    def test_common_rescaling_preserves_all_choices(self):
        # Both terms carry dollar units. A common positive scale changes the
        # objective's level without changing any minimizer.
        for nights in range(1, 6):
            for target, previous in [(-6.14, 0), (4.28, -7), (-2.73, -8), (7.64, 3)]:
                action = dynamic_hedge(target, previous, 3, 0.73, 0.2, nights, 2.17)
                for scale in (0.3, 7.2):
                    self.assertEqual(action, dynamic_hedge(
                        target, previous, 3, scale * 0.73, scale * 0.2, nights, 2.17))

    def test_symmetric_costs_preserve_sign_reversal(self):
        # Real positions are typically short; reversing signs exercises the
        # same trading decision on the opposite side of the book (away from ties).
        for nights in (2, 3, 4, 5):
            long = dynamic_hedge(8.07, -3, 2.8, 1.1, 0.32, nights, 3.11)
            short = dynamic_hedge(-8.07, 3, 2.8, 1.1, 0.32, nights, 3.11)
            self.assertEqual(long, -short)
