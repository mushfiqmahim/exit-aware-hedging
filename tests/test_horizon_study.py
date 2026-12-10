import tempfile
import unittest
from unittest.mock import patch

import numpy as np
import pandas as pd

from hedgelab.backtest import simulate
from hedgelab.horizon_study import (decisions_by_horizon, paired_metrics, run_study,
                                    target_step_history, trade_directions)
from hedgelab.model import cost_aware, estimate_signals
from test_hedge import market


class StudyTests(unittest.TestCase):
    def test_no_future_movement_enters_target_tree_scale(self):
        spy, chains = market()
        cutoff = spy.index[-5]
        signals = estimate_signals(spy, chains)
        original = target_step_history(spy, chains, signals)
        self.assertTrue(np.isfinite(original.at[cutoff]))
        truncated = {d: f for d, f in chains.items() if d <= cutoff}
        earlier = spy.loc[:cutoff]
        replay = target_step_history(earlier, truncated, estimate_signals(earlier, truncated))
        pd.testing.assert_series_equal(original.loc[:cutoff], replay)

    def test_policy_only_changes_shares_and_receives_prior_close(self):
        spy, chains = market()
        signals = estimate_signals(spy, chains)
        baseline = simulate(spy, chains, signals, "cost-aware")
        observed = []
        def same_rule(target, previous, variance, cost, risk, nights, date):
            observed.append((nights, date))
            return cost_aware(target, previous, variance, cost, risk)
        replay = simulate(spy, chains, signals, "cost-aware", share_rule=same_rule)
        pd.testing.assert_frame_equal(baseline, replay)
        self.assertEqual(observed, list(zip([5, 4, 3, 2, 1], replay.decision.iloc[:5])))
        self.assertTrue((paired_metrics(replay, baseline).iloc[:, 1:] == 0).all().all())

    def test_skip_uses_only_the_signal_date_and_preserves_episode_spacing(self):
        spy, chains = market()
        first = spy.index[-12]
        chains[spy.index[-13]]["valid"] = False
        with tempfile.TemporaryDirectory() as output, patch("hedgelab.horizon_study.decision_chart"):
            with self.assertRaisesRegex(ValueError, "No eligible put"):
                run_study(spy, chains, first, output)
            report = run_study(spy, chains, first, output, skip_empty_entries=True)
        self.assertEqual(report["schedule"].included.tolist(), [False, True])
        self.assertEqual(list(report["ledger"].episode.unique()), [spy.index[-6]])

    def test_alternate_risk_scale_flows_into_score_and_paired_differences(self):
        spy, chains = market()
        with tempfile.TemporaryDirectory() as output, patch("hedgelab.horizon_study.decision_chart"):
            report = run_study(spy, chains, spy.index[-12], output, risk_aversion=0.001)
        table = report["summary"].set_index("policy")
        expected = 0.0005 * table.daily_error ** 2 + table.spy_cost_per_day
        np.testing.assert_allclose(table.risk_cost_per_day, expected)
        paired = report["paired"].query("metric == 'risk_cost_per_day_usd'")
        for row in paired.itertuples():
            self.assertAlmostEqual(row.difference, expected[row.candidate] - expected[row.reference])

    def test_direction_classification_separates_crossing_trades(self):
        ledger = pd.DataFrame(dict(step=[4] * 4, shares_before=[-5] * 4,
                                   shares_after=[2, -3, -9, -5], spy_cost=[0.0] * 4))
        row = trade_directions(ledger).iloc[0]
        self.assertEqual((row.toward_zero, row.away_from_zero, row.holds, row.crosses_zero),
                         (1, 1, 1, 1))
        self.assertEqual(row.shares_toward_zero, 7)
        self.assertEqual(row.shares_away_from_zero, 6)

    def test_decisions_by_horizon_counts_changed_positions(self):
        base = pd.DataFrame({"episode": 1, "date": pd.bdate_range("2022-09-01", periods=3),
                             "step": [0, 1, 5], "contract": "put", "shares_after": [-40, -45, 0]})
        other = base.assign(shares_after=[-30, -45, 0])
        table = decisions_by_horizon(base, other).set_index("nights_left")
        self.assertEqual(table.different_positions.to_dict(), {5: 1, 4: 0, 0: 0})
        self.assertEqual(table.at[5, "mean_share_difference"], -10)
        with self.assertRaisesRegex(ValueError, "same dated contracts"):
            decisions_by_horizon(base, other.assign(contract="call"))
