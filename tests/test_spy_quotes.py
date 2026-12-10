from io import StringIO
import unittest

from hedgelab.spy_quotes import closing_snapshot, latest_side_ticks, parse_regular_session


class QuoteBarTests(unittest.TestCase):
    def test_tick_age_uses_each_side_and_excludes_suspicious_or_postclose_updates(self):
        source = StringIO("57599990,990000,100,0,0,P,1,0\n"
                          "57599995,0,0,1000000,300,Q,1,0\n"
                          "57599998,980000,500,0,0,P,1,1\n"
                          "57600000,970000,600,0,0,P,1,0\n")
        events = latest_side_ticks(source)
        self.assertEqual((events["bid"].ms, events["ask"].ms), (57599990, 57599995))
        self.assertEqual((events["bid"].bid_shares, events["ask"].ask_shares), (100, 300))

    def test_all_bid_and_ask_prices_are_in_dollars(self):
        source = StringIO("57540000,998000,999000,997000,998500,400,1000300,1000400,999800,1000000,700\n")
        bar = parse_regular_session(source).iloc[0]
        self.assertEqual((bar.bid_open, bar.bid_high, bar.bid_low, bar.bid),
                         (99.8, 99.9, 99.7, 99.85))
        self.assertEqual((bar.ask_open, bar.ask_high, bar.ask_low, bar.ask),
                         (100.03, 100.04, 99.98, 100.0))
        self.assertEqual((bar.bid_shares, bar.ask_shares), (400, 700))

    def test_close_uses_last_side_fields_and_sizes(self):
        source = StringIO("57540000,998000,999000,997000,998500,400,1000300,1000400,999800,1000000,700\n"
                          "57600000,990000,990000,990000,990000,20,1000100,1000100,1000100,1000100,20\n")
        bars = parse_regular_session(source)
        self.assertEqual(len(bars), 1)
        quote = closing_snapshot(bars, "20131004")
        self.assertEqual((quote["bid"], quote["ask"], quote["bid_shares"], quote["ask_shares"]),
                         (99.85, 100.0, 400, 700))
        self.assertAlmostEqual(bars.half_spread_bp.iloc[0], 10_000 * 0.15 / 199.85)

    def test_no_postclose_or_crossed_fallback(self):
        source = StringIO("57540000,11000,11000,11000,11000,2,10000,10000,10000,10000,1\n")
        with self.assertRaises(ValueError):
            closing_snapshot(parse_regular_session(source), "20131004")
