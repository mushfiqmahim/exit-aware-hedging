"""Clock boundaries, unordered equal-time updates and conditional stock size."""
import tempfile
import unittest
from pathlib import Path

import pandas as pd

from hedgelab.public_tick_study import CLOCKS, SIDE_FIELDS, Side, Snapshot, clock_record, observe, quote_frames, select_strike, summarize


BID = (10., 4, 3, 50)
ASK = (11., 2, 3, 50)


def event(t, bid=BID, ask=ASK):
    return (t, *bid, *ask)


def replay(rows, clocks):
    frame = pd.DataFrame(rows, columns=['timestamp', *SIDE_FIELDS['bid'], *SIDE_FIELDS['ask']])
    return observe([frame], clocks)


class TickReplayTests(unittest.TestCase):
    def test_boundary_and_opposite_side(self):
        rows = [event(1), event(15, (10., 5, 3, 50)), event(20, (12., 5, 3, 50))]
        snaps, at, crossed, _ = replay(rows, [1, 2, 20, 21])
        self.assertIsNone(snaps[1])
        self.assertIsNone(snaps[2].bid_change)
        self.assertIn(20, at)
        self.assertFalse(crossed)
        self.assertEqual(snaps[20].bid_change, 15)
        self.assertIsNone(snaps[20].ask_change)
        self.assertTrue(snaps[20].valid())
        self.assertFalse(snaps[21].valid())

    def test_permuting_conflicting_ties_preserves_result(self):
        alt = (10., 5, 3, 50)
        for ties in [[event(2), event(2, alt)], [event(2, alt), event(2)]]:
            rows = [event(1), *ties, event(3), event(4, (10., 7, 3, 50))]
            snaps, *_ = replay(rows, [3, 4, 5])
            self.assertIsNone(snaps[3].bid)
            self.assertFalse(snaps[3].valid())
            self.assertIsNone(snaps[4].bid_change)
            self.assertEqual(snaps[5].bid_change, 4)

    def test_cost_robust_to_size_ties_is_a_price_only_diagnostic(self):
        stock_rows = [event(99, (100, 2, 5, 0), (100.02, 2, 5, 0)),
                      event(99, (100, 3, 5, 0), (100.02, 2, 5, 0))]
        stock, *_ = replay(stock_rows, [100])
        option, *_ = replay([event(95)], [100])
        record = clock_record(100, option[100], stock[100])
        self.assertFalse(record['valid'])
        self.assertFalse(record['capacity_100x'])
        self.assertEqual(record['candidate_combined_cost_low_usd'], 55.)
        self.assertEqual(record['candidate_combined_cost_high_usd'], 55.)

    def test_static_repeat_and_unobserved_order(self):
        snaps, *_ = replay([event(1), event(5), event(5)], [7])
        self.assertTrue(snaps[7].valid())
        self.assertEqual(snaps[7].same_time_reports, 2)
        self.assertIsNone(snaps[7].ask_change)
        states, _, crossed, diagnostics = replay([event(8), event(3)], [7, 20])
        self.assertEqual(crossed, {7})
        self.assertEqual(diagnostics['max_reversal_ms'], 5)
        self.assertEqual(states[7].at, 3)
        row = clock_record(7, states[7], states[7], crossed=(False, True))
        self.assertTrue(row['option_valid'])
        self.assertFalse(row['stock_valid'])

    def test_units_cost_and_inclusive_thresholds(self):
        option = Snapshot(1050, Side(10, 1, 5, 50), Side(10.4, 1, 5, 50), 1000, 1040, 1)
        stock = Snapshot(1100, Side(100, 5, 7, 0), Side(100.02, 7, 7, 0), 1060, 1100, 1)
        row = clock_record(2000, option, stock)
        self.assertEqual(row['combined_half_spread_usd'], 25)
        self.assertFalse(row['capacity_1x'])
        self.assertTrue(row['capacity_100x'])
        self.assertEqual(row['visible_skew_ms'], 100)
        summary, stages = summarize(pd.DataFrame([row]))
        self.assertEqual(stages.synchronous.tolist(), [0, 0, 1, 1])
        self.assertEqual(summary.strict_verified_spx_spy.item(), 0)

    def test_zero_size_closed_and_missing(self):
        for ask in [Side(11, 0, 5, 50), Side(11, 1, 5, 17), Side(11, 1, 0, 50)]:
            state = Snapshot(100, Side(*BID), ask, 90, 100, 1)
            self.assertFalse(state.valid())
            self.assertFalse(clock_record(200, state, None)['valid'])

    def test_fractional_seconds_and_chunk_order(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / 'quotes.csv'
            stamps = ['2025-08-19T09:30:00' + fraction for fraction in ['.009', '.1', '.09', '.100']]
            rows = [event(t) for t in stamps]
            pd.DataFrame(rows, columns=['timestamp', *SIDE_FIELDS['bid'], *SIDE_FIELDS['ask']]).to_csv(path, index=False)
            [parsed] = list(quote_frames(path))
            start = 9 * 3600000 + 30 * 60000
            self.assertEqual((parsed.timestamp - start).tolist(), [9, 100, 90, 100])
            clocks = [start + i for i in (100, 120)]
            _, at, crossed, diag = observe([parsed.iloc[:2], parsed.iloc[2:]], clocks)
            self.assertEqual(crossed, {start + 100})
            self.assertEqual(at, {start + 100})
            self.assertEqual(diag['max_reversal_ms'], 10)

    def test_actual_interval_and_contract_selection(self):
        self.assertEqual(len(CLOCKS), 389)
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'chain.csv'
            rows = [('SPX', 'PUT', '2025-09-19', 6455), ('SPX', 'PUT', '2025-09-19', 6285),
                    ('SPXW', 'PUT', '2025-09-19', 6450), ('SPX', 'CALL', '2025-09-19', 6450),
                    ('SPX', 'PUT', '2025-09-26', 6449)]
            pd.DataFrame(rows, columns=['symbol', 'right', 'expiration', 'strike']).to_csv(p, index=False)
            self.assertEqual(select_strike(p), 6455)
