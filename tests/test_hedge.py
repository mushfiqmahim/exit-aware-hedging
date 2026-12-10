import unittest

import numpy as np
import pandas as pd

from hedgelab.backtest import intervals, paired_interval, simulate, summarize
from hedgelab.model import cost_aware, estimate_signals, select_put, share_targets


def market():
    dates = pd.bdate_range(end="2022-09-08", periods=52)
    returns = 0.003 * np.sin(np.arange(len(dates)))
    prices = 400 * np.cumprod(1 + returns)
    spy = pd.DataFrame({"close": prices, "dividend": 0.0}, index=dates)
    iv = 0.25 - 2 * returns.cumsum()
    chains = {}
    for i, date in enumerate(dates):
        chains[date] = pd.DataFrame(dict(
            underlying_close=[10 * prices[i]], strike=[4000], dte=[45], valid=[True],
            distance=[abs(400 / prices[i] - 1)], iv=[iv[i]], delta=[-0.5],
            vega=[400.0], mid=[50 + i], bid=[49 + i], ask=[51 + i]),
            index=["put"])
    return spy, chains


class HedgeTests(unittest.TestCase):
    def test_optimal_integer_matches_exhaustive_search(self):
        rng = np.random.default_rng(7)
        for _ in range(150):
            target = rng.uniform(-40, 40)
            previous = int(rng.integers(-40, 41))
            variance = rng.uniform(0.1, 4)
            cost = rng.uniform(0, 1)
            def loss(n):
                return 0.025 * variance * (n - target) ** 2 + cost * abs(n - previous)
            result = cost_aware(target, previous, variance, cost, 0.05)
            self.assertAlmostEqual(loss(result), min(map(loss, range(-50, 51))))

    def test_hold_and_zero_cost_limits(self):
        self.assertEqual(cost_aware(-498.4, -500, 10, 1, 0.001), -500)
        self.assertEqual(cost_aware(-498.4, -500, 10, 0, 0.001), -498)

    def test_known_vol_slope_and_position_units(self):
        spy, chains = market()
        daily = estimate_signals(spy, chains)
        self.assertAlmostEqual(daily.beta.iloc[-1], -2)
        date = spy.index[-1]
        base, statistical = share_targets(chains[date].iloc[0], spy.close.iloc[-1], -2)
        self.assertAlmostEqual(base, -500)
        self.assertAlmostEqual(statistical, -500 - 80000 / spy.close.iloc[-1])

    def test_contract_selection_respects_expiry_and_eligibility(self):
        _, chains = market()
        row = next(iter(chains.values()))
        frame = pd.concat([row] * 4, ignore_index=True)
        frame.index = ["too short", "far strike", "near strike", "invalid"]
        frame["dte"] = [29, 44, 44, 45]
        frame["distance"] = [0, 0.02, 0.005, 0]
        frame.loc["invalid", "valid"] = False
        self.assertEqual(select_put(frame), "near strike")

    def test_equidistant_maturities_rank_strike_before_earlier_expiry(self):
        _, chains = market()
        template = next(iter(chains.values()))
        pool = pd.concat([template] * 3, ignore_index=True)
        pool.index = ["later matching strike", "earlier distant strike", "later distant strike"]
        pool["dte"] = [59, 31, 59]
        pool["distance"] = [0, 0.01, 0.01]
        self.assertEqual(select_put(pool), "later matching strike")
        self.assertEqual(select_put(pool.iloc[1:]), "earlier distant strike")

    def test_end_to_end_cash_reconciliation(self):
        spy, chains = market()
        spy.loc["2022-09-02", "dividend"] = 1.25
        ledger = simulate(spy, chains, estimate_signals(spy, chains), "delta")
        self.assertEqual(ledger.shares_after.tolist(), [-500] * 5 + [0])
        self.assertEqual(ledger.iloc[0].hedge_pnl, 0)
        entry, exit_ = ledger.iloc[0], ledger.iloc[-1]
        option = 100 * (entry.option_fill - exit_.option_fill)
        hedge = -500 * (exit_.spy_fill - entry.spy_fill + 1.25)
        expected = option + hedge - 500 * (entry.spy_fill + exit_.spy_fill) / 10000
        self.assertAlmostEqual(summarize(ledger)["net_pnl"], expected)
        daily = intervals(ledger)
        self.assertEqual(len(daily), 5)
        np.testing.assert_allclose(daily.net, daily.gross - daily.spy_cost - daily.option_cost)
        self.assertAlmostEqual(daily.spy_cost.sum(), ledger.spy_cost.sum())
        self.assertAlmostEqual(daily.option_cost.sum(), ledger.option_cost.sum())
        self.assertEqual(ledger.trade.sum(), 0)
        self.assertTrue((ledger.decision < ledger.date).all())

    def test_execution_day_cannot_change_its_own_order(self):
        spy, chains = market()
        original = simulate(spy, chains, estimate_signals(spy, chains), "cost-aware")
        date = pd.Timestamp("2022-09-05")
        chains[date].loc["put", ["iv", "delta", "vega"]] = [0.8, -0.99, 3]
        spy.loc[date, "close"] *= 1.3
        changed = simulate(spy, chains, estimate_signals(spy, chains), "cost-aware")
        np.testing.assert_array_equal(original.loc[original.date <= date, "trade"],
                                      changed.loc[changed.date <= date, "trade"])

    def test_missing_held_quote_is_visible(self):
        spy, chains = market()
        signals = estimate_signals(spy, chains)
        date = pd.Timestamp("2022-09-05")
        chains[date] = chains[date].iloc[:0]
        with self.assertRaises(KeyError):
            simulate(spy, chains, signals, "delta")


    def test_paired_interval_is_zero_for_identical_hedges_and_needs_same_intervals(self):
        spy, chains = market()
        signals = estimate_signals(spy, chains)
        first = spy.index[-12]
        delta = simulate(spy, chains, signals, "delta", first_entry=first)
        self.assertEqual(paired_interval(delta, delta).tolist(), [0.0, 0.0])
        lo, hi = paired_interval(simulate(spy, chains, signals, "unhedged", first_entry=first), delta)
        self.assertLessEqual(lo, hi)
        with self.assertRaisesRegex(ValueError, "identical intervals"):
            paired_interval(delta, delta.loc[delta.episode == delta.episode.iloc[0]])


if __name__ == "__main__":
    unittest.main()
