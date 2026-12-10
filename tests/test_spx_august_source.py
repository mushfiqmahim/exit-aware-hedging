import unittest

import pandas as pd

from hedgelab.spx_august_source import normalize_puts


class AugustSourceTest(unittest.TestCase):
    def setUp(self):
        self.day = pd.Timestamp("2019-08-01")
        self.put = dict(UnderlyingSymbol="SPX", UnderlyingPrice=2950., Exchange="*",
                        OptionSymbol="SPX190920P02950000", Type="put", Expiration="09/20/2019",
                        DataDate="08/01/2019", Strike=2950, Bid=23.8, Ask=24.2,
                        IV=.15, Delta=-.47, Gamma=.0042)

    def test_root_date_identity_and_quotes(self):
        rows = pd.DataFrame([self.put, dict(self.put, OptionSymbol="SPXW190920P02950000"),
                             dict(self.put, OptionSymbol="SPX190920P02940000",
                                  Strike=2940, Ask=23)])
        chain = normalize_puts(rows, self.day)
        self.assertEqual(chain.index.tolist(), [self.put["OptionSymbol"]])
        self.assertEqual(chain.dte.iat[0], 50)
        self.assertEqual(chain.mid.iat[0], 24)
        self.assertTrue(chain.valid.iat[0])

    def test_infinite_prices_cannot_be_used_as_marks(self):
        for field in ("UnderlyingPrice", "Ask"):
            with self.subTest(field=field), self.assertRaises(ValueError):
                normalize_puts(pd.DataFrame([dict(self.put, **{field: float("inf")})]), self.day)

    def test_invalid_mark_is_not_substituted(self):
        for changes in (dict(Strike=2900), dict(Expiration="09/21/2019"),
                        dict(DataDate="08/02/2019")):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                normalize_puts(pd.DataFrame([dict(self.put, **changes)]), self.day)
