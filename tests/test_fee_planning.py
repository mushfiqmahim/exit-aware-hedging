import unittest
from pathlib import Path

import numpy as np
import pandas as pd

from hedgelab.backtest import simulate
from hedgelab.fee_planning import RATES, charge, cost_grid
from hedgelab.model import estimate_signals
from test_hedge import market


class FeePlanningTests(unittest.TestCase):
    def test_repricing_preserves_orders_and_includes_entry_and_exit(self):
        spy, chains = market()
        ledger = simulate(spy, chains, estimate_signals(spy, chains), "delta")
        repriced = charge(ledger, 2.0)
        self.assertTrue(repriced.trade.equals(ledger.trade))
        np.testing.assert_allclose(repriced.spy_cost, ledger.spy_cost * 2)
        np.testing.assert_allclose(repriced.net, ledger.net - ledger.spy_cost)
        self.assertGreater(repriced.spy_cost.iloc[0], 0)
        self.assertGreater(repriced.spy_cost.iloc[-1], 0)

    def test_full_grid_keeps_planning_and_charging_independent(self):
        spy, chains = market()
        result = cost_grid(spy, chains, spy.index[-12])
        self.assertEqual(len(result), 3 * len(RATES) ** 2)
        for _, group in result.groupby(["policy", "planned_bps"]):
            self.assertEqual(group.daily_error.nunique(), 1)
            self.assertEqual(group.turnover_usd.nunique(), 1)
            np.testing.assert_allclose(group.spy_cost, group.charged_bps * group.turnover_usd / 10000)
        daily = result.loc[result.policy == "daily-delta"]
        self.assertEqual(daily.turnover_usd.nunique(), 1)
        self.assertEqual(daily.score_minus_daily_delta.abs().max(), 0.0)
        self.assertEqual(result.loc[result.planned_bps == 1.0,
                                    "score_minus_same_policy_1bp_plan"].abs().max(), 0.0)
        dynamic = result.loc[result.policy == "five-night"]
        self.assertGreater(dynamic.turnover_usd.nunique(), 1)

    def test_published_grid_reproduces_committed_one_basis_point_results(self):
        results = Path(__file__).resolve().parents[1] / "results"
        grid = pd.read_csv(results / "fee-planning.csv")
        benchmark = pd.read_csv(results / "benchmarks" / "summary.csv")
        actual = grid.query("planned_bps == 1 and charged_bps == 1").set_index("policy")
        expected = benchmark.query("sample == 'SPY-2024'").set_index("policy")
        self.assertEqual(set(actual.index), {"daily-delta", "one-step", "five-night"})
        for column in ["episodes", "intervals", "daily_error", "worst_net_day", "net_pnl",
                       "shares_traded", "turnover_usd", "spy_cost", "option_cost", "risk_cost_per_day"]:
            np.testing.assert_allclose(actual[column], expected.loc[actual.index, column],
                                       rtol=1e-10, atol=1e-10)
