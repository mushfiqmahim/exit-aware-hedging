"""Independent asymmetric two-point Bellman checks for the skew stress."""
from functools import lru_cache
import math
import unittest

from hedgelab.horizon import dynamic_hedge


class SkewTreeTests(unittest.TestCase):
    def test_asymmetric_actions_match_exhaustive_paths(self):
        target, previous, step = -1.3, 1, 1.2
        candidates = range(-12, 13)
        for p in (0.2, 0.4, 0.6, 0.8):
            up = step * math.sqrt((1 - p) / p)
            down = -step * math.sqrt(p / (1 - p))
            self.assertAlmostEqual(p * up + (1 - p) * down, 0)
            self.assertAlmostEqual(p * up**2 + (1 - p) * down**2, step**2)

            @lru_cache(None)
            def tree(nights_left, t, inventory):
                if nights_left == 0:
                    return 0.7 * abs(inventory)
                return min(loss(nights_left, t, inventory, h) for h in candidates)

            def loss(nights_left, t, inventory, h):
                local = 0.25 * (h - t)**2 + 0.7 * abs(h - inventory)
                return (local + p * tree(nights_left - 1, t + up, h)
                        + (1 - p) * tree(nights_left - 1, t + down, h))

            for nights in (2, 4):
                choice = dynamic_hedge(target, previous, 0.5, 0.7, 1, nights, step,
                                       up_probability=p)
                self.assertAlmostEqual(loss(nights, target, previous, choice),
                                       tree(nights, target, previous))

    def test_invalid_probabilities(self):
        for p in (0, 1, -0.01, float("nan")):
            with self.assertRaises(ValueError):
                dynamic_hedge(0, 0, 1, 1, 1, 3, 1, up_probability=p)
