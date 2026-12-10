import math
import unittest
from types import SimpleNamespace

from hedgelab.benchmarks import band_move, compare, full_entry, ww_half_width
from hedgelab.model import cost_aware, gamma_shares
from test_hedge import market


class BenchmarkTests(unittest.TestCase):
    def test_gamma_shares_matches_closed_form_black_scholes(self):
        spot, vol, dte = 450.0, 0.2, 45
        tau = dte / 365
        d1 = 0.5 * vol * math.sqrt(tau)  # zero rate, forward-ATM strike
        put = SimpleNamespace(dte=dte, iv=vol, underlying_close=spot,
                              delta=0.5 * (1 + math.erf(d1 / math.sqrt(2))) - 1)
        expected = 100 * math.exp(-d1 * d1 / 2) / math.sqrt(2 * math.pi) / (spot * vol * math.sqrt(tau))
        self.assertAlmostEqual(gamma_shares(put, spot), expected, places=9)
        self.assertAlmostEqual(gamma_shares(put, spot), 1.262, places=3)
        # SPX contract measured in SPY shares per $1 SPY: scale by (S_und / S_spy)^2.
        self.assertAlmostEqual(gamma_shares(put, spot / 10), 100 * expected, places=7)

    def test_ww_half_width_formula_and_scaling(self):
        # S = 450, 1 bp one-way, gamma 1.262 shares/$, lambda 1e-4: H = 10.24 shares.
        self.assertAlmostEqual(ww_half_width(1.262, 0.045, 0.0001), 10.24, places=2)
        h = ww_half_width(2.0, 0.03, 0.0001)
        self.assertAlmostEqual(h ** 3, 1.5 * 0.03 * 4.0 / 0.0001)
        self.assertAlmostEqual(ww_half_width(2.0, 0.24, 0.0001), 2 * h)   # cost^(1/3)
        self.assertAlmostEqual(ww_half_width(16.0, 0.03, 0.0001), 4 * h)  # gamma^(2/3)
        self.assertEqual(ww_half_width(0.0, 0.03, 0.0001), 0.0)

    def test_band_move_holds_inside_and_trades_to_nearest_edge(self):
        self.assertEqual(band_move(-40.3, -35, 10.5), -35)       # inside: hold
        self.assertEqual(band_move(-40.5, -30, 10.5), -30)       # exactly on the edge: hold
        self.assertEqual(band_move(-40.3, 0, 10.5), -30)         # above: floor(-29.8), inside the band
        self.assertEqual(band_move(-40.3, -60, 10.5), -50)       # below: ceil(-50.8), inside the band
        self.assertEqual(band_move(12.0, 0, 3.0), 9)
        self.assertEqual(band_move(5.0, 5, 0.0), 5)
        # With H >= 1 the integer edge always lies in the band, on the side the position came from.
        for target in (-40.3, -7.5, 0.2, 13.9):
            for half in (1.0, 2.7, 9.35, 18.3):
                for previous in range(-80, 81, 7):
                    shares = band_move(target, previous, half)
                    self.assertLessEqual(abs(shares - target), half + 1e-9)
                    self.assertGreaterEqual((shares - target) * (previous - target), 0)

    def test_full_entry_only_replaces_initial_decision(self):
        args = (-47.8, -12, 25, 0.04, 0.0001)
        self.assertEqual(full_entry(*args, 5, None), -48)
        self.assertEqual(full_entry(*args, 4, None), cost_aware(*args))

    def test_matched_entries_and_declared_score(self):
        spy, chains = market()
        summary, paired = compare(spy, chains, spy.index[-12])
        rows = summary.set_index("policy")
        self.assertEqual(rows.loc["matched-entry-then-one-step", "median_entry_shares"],
                         rows.loc["five-night", "median_entry_shares"])
        self.assertEqual(rows.episodes.unique().tolist(), [2])
        for row in paired.loc[paired.metric == "risk_cost_per_day_usd"].itertuples():
            self.assertAlmostEqual(row.difference,
                                   rows.at["five-night", "risk_cost_per_day"]
                                   - rows.at[row.reference, "risk_cost_per_day"])

    def test_available_case_subset_preserves_original_entry_grid(self):
        spy, chains = market()
        start = spy.index[-12]
        keep = spy.index[-6]
        summary, _ = compare(spy, chains, start, entry_dates=[keep])
        self.assertEqual(summary.episodes.unique().tolist(), [1])
        self.assertEqual(summary.intervals.unique().tolist(), [5])
        with self.assertRaisesRegex(ValueError, "subset of eligible"):
            compare(spy, chains, start, entry_dates=[spy.index[-5]])
