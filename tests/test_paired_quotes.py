"""Causal quote selection, input provenance, displayed capacity and terminal cash."""
import unittest

import numpy as np
import pandas as pd

from hedgelab.paired_quotes import EVENTS, GROSS_INTERVALS, check_manifest, contrasts, replay


PUT = 'SPX221021P03955000'


def fixture():
    dates = pd.bdate_range('2022-09-06', periods=7)
    opens = dates.tz_localize('America/New_York') + pd.Timedelta(hours=9, minutes=30)
    closes = opens + pd.Timedelta(hours=6, minutes=30)
    schedule = pd.DataFrame({'open': opens, 'close': closes}, index=dates)
    schedule.loc[dates[-1], 'close'] -= pd.Timedelta(hours=3)  # Synthetic early close.
    days = pd.DataFrame(dict(close=100., dividend=[0, 0, .5, 0, 0, 0, 0]), index=dates)
    q = np.array([-2, 1, 0, -1, 0, 2])
    after = np.cumsum(q)
    fee = abs(q) * .01
    book = pd.DataFrame(dict(policy='five-night', episode=dates[1], date=dates[1:], decision=dates[:-1],
                             contract=PUT, step=range(6), shares_before=after-q, trade=q, shares_after=after,
                             spy_cost=fee, spy_fill=np.where(q != 0, 100., np.nan),
                             option_fill=[8., np.nan, np.nan, np.nan, np.nan, 7.],
                             net=np.array([0., -1, 0, 0, 0, 100]) - fee))
    events = []
    for i, date in enumerate(dates[1:]):
        cutoff = schedule.at[date, 'close'] - pd.Timedelta(minutes=1)
        timestamp = (cutoff - pd.Timedelta(milliseconds=10)).isoformat()
        for symbol, mid in [('SPY', [100,101,102,99,98,97][i]), (PUT, [8,9,7,6,6,5][i])]:
            events.append(dict(symbol=symbol, source='synthetic', event_ts=timestamp, sequence=1,
                               bid_ts=timestamp, ask_ts=timestamp, bid=mid-1., ask=mid+1.,
                               bid_size=10, ask_size=10))
    return book, pd.DataFrame(events)[EVENTS], schedule, days


class PairedQuotesTests(unittest.TestCase):
    def test_hand_calculated_marked_and_direct_cash(self):
        book, quotes, schedule, days = fixture()
        coverage, episodes = replay(book, quotes, schedule, days)
        result = episodes.iloc[0]
        self.assertEqual(coverage.status.tolist(), ['ok'] * 6)
        self.assertEqual(coverage.iloc[-1].cutoff_utc.tz_convert('America/New_York').strftime('%H:%M'), '12:59')
        self.assertAlmostEqual(result.baseline_net, 98.94)
        # Premium +100, stock proceeds 198-102+98-196 = -2, short-share dividend -1.
        self.assertEqual(result.quote_reference_net, 97.)
        self.assertEqual((result.spy_crossing, result.spx_crossing), (6., 200.))
        self.assertAlmostEqual(result.change_from_baseline, -1.94)
        self.assertEqual(result[GROSS_INTERVALS].tolist(), [-103, 199, 103, 2, 102])

    def test_asof_does_not_borrow_future_or_earlier_valid_quote(self):
        book, quotes, schedule, days = fixture()
        broken = quotes.iloc[[0]].assign(sequence=2, ask=90)  # Latest update at same timestamp crosses.
        future = broken.copy()
        future['event_ts'] = (schedule.iloc[1].close - pd.Timedelta(seconds=59)).isoformat()
        future['ask'] = 102.
        quotes = pd.concat([future, quotes, broken], ignore_index=True)
        audit, episodes = replay(book, quotes, schedule, days)
        self.assertEqual(audit.iloc[0].spy_status, 'crossed')
        self.assertTrue(pd.isna(episodes.iloc[0].quote_reference_net))
        with self.assertRaisesRegex(ValueError, 'Ambiguous'):
            replay(book, pd.concat([quotes, broken]), schedule, days)

    def test_missing_hold_stale_side_and_cross_market_skew(self):
        book, quotes, schedule, days = fixture()
        quotes = quotes.drop(4)  # Missing SPY on a hold; prior-session quote cannot substitute.
        quotes.loc[1, 'ask_ts'] = (pd.Timestamp(quotes.loc[1, 'event_ts']) - pd.Timedelta(seconds=2)).isoformat()
        quotes.loc[2, 'bid_ts'] = (pd.Timestamp(quotes.loc[2, 'event_ts']) - pd.Timedelta(milliseconds=101)).isoformat()
        audit, scores = replay(book, quotes, schedule, days)
        self.assertEqual(audit.iloc[0].spx_status, 'stale')
        self.assertEqual(audit.iloc[1].status, 'asynchronous')
        self.assertEqual(audit.iloc[2].spy_status, 'missing')
        self.assertEqual(scores.iloc[0].qualified_sessions, 3)
        self.assertTrue(pd.isna(scores.iloc[0].quote_reference_net))

    def test_display_size_units(self):
        book, quotes, schedule, days = fixture()
        quotes.loc[0, 'bid_size'] = 1
        audit, _ = replay(book, quotes, schedule, days)
        self.assertEqual(audit.iloc[0].status, 'SPY size')
        quotes['ask_size'] = quotes.ask_size.astype(float)
        quotes.loc[1, 'ask_size'] = .5
        audit, _ = replay(book, quotes, schedule, days)
        self.assertEqual(audit.iloc[0].spx_status, 'invalid size')

    def test_paired_score_pools_only_common_gross_intervals(self):
        def row(episode, policy, gross, cost):
            return dict(episode=episode, policy=policy, quote_reference_net=sum(gross) - cost,
                        spy_crossing=cost, **dict(zip(GROSS_INTERVALS, gross, strict=True)))

        missing = [np.nan] * 5
        cases = [row('A', 'five-night', [1, 2, 3, 4, 5], 1), row('A', 'daily-delta', [0] * 5, 4),
                 row('B', 'five-night', [6, 7, 8, 9, 10], 2), row('B', 'daily-delta', [0] * 5, 1),
                 row('C', 'five-night', [1e6] * 5, 5), row('C', 'daily-delta', missing, np.nan),
                 row('D', 'five-night', missing, np.nan), row('D', 'daily-delta', [1e6] * 5, 4)]
        cases.extend(row(e, 'one-step', missing, np.nan) for e in 'ABC')
        cases.append(row('D', 'one-step', [0] * 5, 0))
        out = contrasts(pd.DataFrame(cases)).set_index('reference')
        delta = out.loc['daily-delta']
        self.assertEqual((delta.planned_episodes, delta.common_episodes, delta.common_intervals), (4, 2, 10))
        # Sample variance of 1 through 10 is 55/6; the comparator has constant gross P&L.
        self.assertAlmostEqual(delta.candidate_daily_error ** 2, 55 / 6)
        self.assertAlmostEqual(delta.candidate_spy_crossing_per_interval, .3)
        self.assertAlmostEqual(delta.candidate_risk_cost_per_interval, .3 + .00005 * 55 / 6)
        self.assertAlmostEqual(delta.reference_risk_cost_per_interval, .5)
        self.assertAlmostEqual(delta.risk_cost_difference, -.2 + .00005 * 55 / 6)
        self.assertEqual(delta.net_difference, 57)
        self.assertEqual(out.at['one-step', 'common_intervals'], 0)
        self.assertTrue(pd.isna(out.at['one-step', 'risk_cost_difference']))
        self.assertTrue(pd.isna(out.at['one-step', 'net_difference']))

    def test_reject_bad_baseline_hindsight_and_naive_timestamp(self):
        book, quotes, schedule, days = fixture()
        with self.assertRaisesRegex(ValueError, 'cash'):
            replay(book.assign(net=0), quotes, schedule, days)
        with self.assertRaisesRegex(ValueError, 'previous-session'):
            replay(book.assign(decision=book.date), quotes, schedule, days)
        quotes.loc[0, 'event_ts'] = '2022-09-07 15:59:00'
        with self.assertRaisesRegex(ValueError, 'timezone'):
            replay(book, quotes, schedule, days)

    def test_manifest_requires_documented_national_scope_and_bound_input(self):
        _, quotes, _, _ = fixture()
        feed = dict(coverage='national_nbbo', documentation='https://example.com/fields',
                    source='synthetic', normalization='Illustrative unit test only')
        manifest = {'sha256': 'abc', 'feeds': {'SPX': feed, 'SPY': feed}}
        check_manifest(manifest, 'abc', quotes)
        with self.assertRaisesRegex(ValueError, 'digest'):
            check_manifest(manifest, 'xyz', quotes)
        manifest['feeds']['SPY'] = dict(feed, coverage='single_venue')
        with self.assertRaisesRegex(ValueError, 'national'):
            check_manifest(manifest, 'abc', quotes)
