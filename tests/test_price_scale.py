import unittest

import pandas as pd

from hedgelab.horizon_study import RISK_AVERSION, risk_cost
from hedgelab.price_scale import price_scale


class PriceScaleTests(unittest.TestCase):
    def test_reference_uses_only_the_last_pre_entry_close(self):
        dates = pd.to_datetime(["2016-02-26", "2016-02-29", "2016-03-01"])
        spy = pd.DataFrame({"close": [253, 250, 500]}, index=dates)
        close, factor = price_scale(spy, dates[-1])
        self.assertEqual((close, factor), (250, 2))
        spy.at[dates[-1], "close"] = 800
        self.assertEqual(price_scale(spy, dates[-1]), (close, factor))
        with self.assertRaises(ValueError):
            price_scale(spy, dates[0])

    def test_rescaled_net_exposure_and_cost_have_identical_score(self):
        factor, variance, cost = 3.2, 140.0, 0.5
        actual = factor * risk_cost(variance, cost, RISK_AVERSION * factor)
        expected = risk_cost(variance * factor**2, cost * factor, RISK_AVERSION)
        self.assertAlmostEqual(actual, expected)
