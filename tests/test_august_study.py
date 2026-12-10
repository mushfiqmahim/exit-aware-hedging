import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

from hedgelab.august_study import SESSIONS, gamma_step, plan_episodes, rolling_variance, run


def sample():
    full = pd.bdate_range("2019-04-01", SESSIONS[-1])
    history = pd.DataFrame({"close": 290 + np.sin(np.arange(len(full)) * 0.5),
                            "dividend": 0.}, index=full)
    spy = history.loc[SESSIONS]
    chains = {}
    for i, (d, ref) in enumerate(spy.close.items()):
        chains[d] = pd.DataFrame({"strike": [2900], "distance": [0.001], "dte": [40],
                                  "underlying_close": [ref * 10], "delta": [-0.48],
                                  "gamma": [.0020], "valid": [True],
                                  "bid": [45 + .4*i], "ask": [46 + .4*i],
                                  "mid": [45.5 + .4*i]}, index=["test_put"])
    return spy, chains, history


class AugustStudyTests(unittest.TestCase):
    def test_22_session_schedule_and_held_quote_failure(self):
        spy, chains, _ = sample()
        date = SESSIONS[3]
        chains[date] = chains[date].iloc[:0]
        plan, decisions = plan_episodes(spy, chains)
        self.assertEqual(plan.episode.dt.day.tolist(), [2, 12, 20])
        self.assertEqual(plan.reason.tolist(), ["missing selected mark", "included", "included"])
        self.assertEqual(plan.missing_dates.iloc[0], date.strftime("%Y-%m-%d"))
        self.assertNotIn(SESSIONS[0], decisions)

    def test_point_in_time_dollar_variance_and_gamma_units(self):
        spy, chains, history = sample()
        first = SESSIONS[0]
        observed = rolling_variance(history, spy.index)
        prior = history.close.diff().add(history.dividend).loc[:first].tail(40)
        self.assertAlmostEqual(observed.at[first], prior.std(ddof=1)**2)
        history.loc[history.index > first, "close"] *= 2
        self.assertEqual(observed.at[first], rolling_variance(history, spy.index).at[first])
        put = chains[first].iloc[0]
        self.assertAlmostEqual(gamma_step(put, spy.at[first, "close"], 4.), 40.)

    def test_no_vega_needed_and_all_cash_accounts_reconcile(self):
        spy, chains, history = sample()
        with tempfile.TemporaryDirectory() as tmp:
            run(spy, chains, history, Path(tmp))
            episodes = pd.read_csv(Path(tmp) / "episodes.csv")
            summary = pd.read_csv(Path(tmp) / "summary.csv", index_col="policy")
        self.assertEqual(len(episodes), 12)
        self.assertTrue(episodes.reconciliation_residual.abs().lt(1e-6).all())
        self.assertNotIn("option_cost", episodes)
        self.assertEqual(summary.at["unhedged", "shares_traded"], 0)
        self.assertEqual(summary.at["daily-delta", "shares_traded"], 2880)
        self.assertTrue(summary.intervals.eq(15).all())


if __name__ == "__main__":
    unittest.main()
