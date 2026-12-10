from io import BytesIO
import unittest

from hedgelab.nyse_venue import clock_ns, venue_snapshot


class VenueQuoteTests(unittest.TestCase):
    def test_clock_tie_and_decision_boundary(self):
        feed = BytesIO(b"34,5,09:30:01.100000000,SPY,1,O,~,,,,,,~,O\n"
                       b"140,6,15:59:59.999999999,SPY,2,402,100,400,300,R, \n"
                       b"140,7,15:59:59.999999999,SPY,3,401,200,400,400,R, \n"
                       b"140,8,15:59:59.999999999,SPYG,9,555,700,544,800,R, \n"
                       b"140,9,16:00:00.000000000,SPY,4,0,0,0,0,R, \n")
        row = venue_snapshot(feed, "20231002")
        self.assertEqual((row["bid"], row["ask"], row["bid_shares"], row["ask_shares"]),
                         (400, 401, 400, 200))
        self.assertEqual((row["age_ns"], row["updates"]), (1, 3))

    def test_withdrawn_last_quote_is_not_replaced_by_an_older_price(self):
        feed = BytesIO(b"34,5,09:30:01.100000000,SPY,1,O,~,,,,,,~,O\n"
                       b"140,6,15:59:59.000000000,SPY,2,402,100,400,300,R, \n"
                       b"140,7,15:59:59.999999999,SPY,3,0,0,0,0,R, \n"
                       b"140,8,16:00:01.100000000,SPY,4,402,100,400,300,R, \n")
        with self.assertRaisesRegex(ValueError, "unavailable"):
            venue_snapshot(feed, "20231002")

    def test_gap_or_halt_invalidates_the_snapshot(self):
        records = (b"34,5,09:30:01.100000000,SPY,1,O,~,,,,,,~,O\n"
                   b"140,6,15:59:59.000000000,SPY,2,402,100,400,300,R, \n"
                   b"140,7,16:00:01.100000000,SPY,3,402,100,400,300,R, \n")
        with self.assertRaisesRegex(ValueError, "sequence"):
            venue_snapshot(BytesIO(records.replace(b"SPY,3,402", b"SPY,4,402")), "20231002")
        with self.assertRaisesRegex(ValueError, "status"):
            venue_snapshot(BytesIO(records.replace(b",O,~,", b",H,H,")), "20231002")

    def test_clock_parses_nanoseconds_and_rejects_other_precision(self):
        self.assertEqual(clock_ns(b"15:59:59.999999999"), 16 * 3600 * 10**9 - 1)
        with self.assertRaisesRegex(ValueError, "nanosecond"):
            clock_ns(b"15:59:59.999")
