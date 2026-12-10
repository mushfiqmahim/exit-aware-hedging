import unittest

import pandas as pd

from hedgelab.multiyear import audit_positions, date_list, expiration_codes, summarize_years


class YearPanelTests(unittest.TestCase):
    def test_saturday_then_friday_or_holiday_thursday(self):
        sessions = pd.bdate_range("2014-01-01", "2023-04-30").drop(pd.Timestamp("2022-04-15"))
        old = expiration_codes(2014, sessions)
        modern = expiration_codes(2022, sessions)
        self.assertIn(pd.Timestamp("2014-04-19"), old)
        self.assertNotIn(pd.Timestamp("2014-04-18"), old)
        self.assertIn(pd.Timestamp("2022-04-14"), modern)
        self.assertNotIn(pd.Timestamp("2022-04-15"), modern)
        self.assertIn(pd.Timestamp("2022-07-15"), modern)
        self.assertNotIn(pd.Timestamp("2022-07-08"), modern)

    def test_missing_held_mark_disqualifies_a_selected_episode(self):
        days = pd.bdate_range("2020-03-02", periods=7)
        spy = pd.DataFrame(index=days)
        chain = pd.DataFrame({"valid": [True, True], "dte": [45, 45],
                              "strike": [95, 100], "distance": [0.05, 0]}, index=["other", "atm"])
        chains = {d: chain for d in days}
        chains[days[3]] = chain.drop("atm")
        row = audit_positions(spy, chains, days[1]).iloc[0]
        self.assertEqual(row.reason, "missing selected mark")
        self.assertEqual(row.missing_dates, str(days[3].date()))

    def test_equal_years_ignore_unequal_episode_counts(self):
        frame = pd.DataFrame({"year": [2021, 2021, 2022, 2022], "episodes": [1, 1, 9, 9],
                              "policy": ["five-night", "one-step"] * 2,
                              "risk_cost_per_day": [1, 3, 5, 4]})
        row, influence = summarize_years(frame)
        self.assertEqual(row.iloc[0].mean_difference, -0.5)
        self.assertEqual(row.iloc[0].mean_excluding_2022, -2)
        self.assertEqual(set(influence.remaining_mean), {-2, 1})


    def test_date_list_is_one_csv_cell(self):
        self.assertEqual(date_list(pd.DatetimeIndex(["2022-01-03", "2022-01-04"])),
                         "2022-01-03|2022-01-04")
        self.assertEqual(date_list(pd.DatetimeIndex([])), "")


if __name__ == "__main__":
    unittest.main()
