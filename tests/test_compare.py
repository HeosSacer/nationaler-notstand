import unittest
from datetime import date, timedelta

from fetch.compare import (alert_level, comparison, de, direction, fmt_period, headline,
                           rolling_pair, signed, year_ago_pair)


class FormatTest(unittest.TestCase):
    def test_de(self):
        self.assertEqual(de(151286, 0), "151.286")
        self.assertEqual(de(1234.5), "1.234,5")
        self.assertEqual(de(-4.1), "−4,1")
        self.assertEqual(de(-0.01), "0,0")

    def test_signed(self):
        self.assertEqual(signed(3.0), "+3,0")
        self.assertEqual(signed(-18.77, 0), "−19")

    def test_signed_rounding_to_zero(self):
        self.assertEqual(signed(0.01), "0,0")
        self.assertEqual(signed(-0.04), "0,0")
        self.assertEqual(signed(0.4, 0), "0")

    def test_fmt_period(self):
        self.assertEqual(fmt_period("2017-11"), "11/2017")
        self.assertEqual(fmt_period("2021-Q3"), "Q3/2021")
        self.assertEqual(fmt_period("2024"), "2024")
        self.assertEqual(fmt_period("2026-12-10"), "10.12.2026")


class PairTest(unittest.TestCase):
    def test_monthly(self):
        pts = [["2025-10", 92.3], ["2025-11", 91.0], ["2026-10", 90.0]]
        self.assertEqual(year_ago_pair(pts), (["2026-10", 90.0], ["2025-10", 92.3]))

    def test_quarterly_and_yearly(self):
        self.assertEqual(year_ago_pair([["2025-Q2", 1.0], ["2026-Q2", 2.0]])[1], ["2025-Q2", 1.0])
        self.assertEqual(year_ago_pair([["2023", 1.0], ["2024", 2.0]])[1], ["2023", 1.0])

    def test_missing_previous(self):
        self.assertIsNone(year_ago_pair([["2026-09", 1.0], ["2026-10", 2.0]]))
        self.assertIsNone(year_ago_pair([]))

    def test_daily_nearest_within_three_days(self):
        pts = [["2025-12-08", 1.0], ["2025-12-11", 2.0], ["2026-12-10", 3.0]]
        self.assertEqual(year_ago_pair(pts)[1], ["2025-12-11", 2.0])

    def test_rolling_means(self):
        pts, day = [], date(2025, 1, 1)
        while day <= date(2026, 1, 31):
            pts.append([day.isoformat(), 20.0 if day.year == 2026 else 10.0])
            day += timedelta(days=1)
        self.assertEqual(rolling_pair(pts), (["2026-01-31", 20.0], ["2025-01-31", 10.0]))


class DirectionTest(unittest.TestCase):
    def test_direction(self):
        self.assertEqual(direction(90.0, 92.3, "down"), "worse")
        self.assertEqual(direction(4.1, 3.8, "up"), "worse")
        self.assertEqual(direction(63.4, 64.0, "up"), "better")
        self.assertEqual(direction(100.0, 100.4, "up"), "same")

    def test_comparison(self):
        comp = comparison([["2025", 100.0], ["2026", 103.0]], "up")
        self.assertEqual(comp, {"latest": ["2026", 103.0], "previous": ["2025", 100.0], "direction": "worse"})
        self.assertIsNone(comparison([["2026", 1.0]], "up"))

    def test_comparison_uses_given_pair(self):
        comp = comparison([["2026-12-09", 5.0]], "up", (["2026-12-09", 40.0], ["2025-12-09", 50.0]))
        self.assertEqual(comp["direction"], "better")


class LevelTest(unittest.TestCase):
    def test_levels(self):
        self.assertEqual(alert_level(["worse"] * 12 + ["better"] * 3)["level"], 4)
        self.assertEqual(alert_level(["worse"] * 13 + ["better"] * 2)["level"], 5)
        self.assertEqual(alert_level(["worse"] * 3 + ["better"] * 12)["level"], 1)
        level = alert_level(["worse", "better", "same", None])
        self.assertEqual((level["total"], level["worse"], level["better"], level["same"]), (3, 1, 1, 1))
        self.assertEqual(level["level"], 2)
        self.assertEqual(level["name"], "Beobachten")
        self.assertEqual(alert_level([])["level"], 1)


class HeadlineTest(unittest.TestCase):
    def test_drop_from_peak(self):
        pts = [["2017-11", 110.8], ["2020-04", 73.3], ["2025-10", 92.3], ["2026-10", 90.0]]
        self.assertEqual(headline(pts, "down", "monthly"), "−19 % seit dem Hoch 11/2017")

    def test_rise_from_low(self):
        pts = [["2015-Q1", 162.8], ["2021-Q3", 93.3], ["2026-Q2", 183.1]]
        self.assertEqual(headline(pts, "up", "quarterly"), "+96 % seit dem Tief Q3/2021")

    def test_rate_uses_points(self):
        pts = [["2023-02", 3.0], ["2025-10", 3.8], ["2026-10", 4.1]]
        self.assertEqual(headline(pts, "up", "monthly", 1, " %"), "+1,1 Prozentpunkte seit dem Tief 02/2023")

    def test_projection_wins(self):
        self.assertEqual(headline([["2025", 35.9]], "up", "yearly", 1, "", [["2025", 35.9], ["2070", 50.2]]),
                         "Prognose 2070: 50,2")

    def test_record(self):
        pts = [["2010", 100.0], ["2012", 95.0], ["2015", 99.0], ["2020", 98.0], ["2026", 96.0]]
        self.assertEqual(headline(pts, "down", "yearly"), "Niedrigster Wert seit 2012")

    def test_streak(self):
        pts = [["2026-05", 100.0], ["2026-06", 101.0], ["2026-07", 102.0], ["2026-08", 103.0], ["2026-09", 104.0]]
        self.assertEqual(headline(pts, "up", "monthly"), "4 Monate in Folge gestiegen")

    def test_fallback_change(self):
        pts = [["2025", 100.0], ["2026", 103.0]]
        self.assertEqual(headline(pts, "up", "yearly", comp=comparison(pts, "up")), "+3,0 % ggü. Vorjahr")

    def test_daily_uses_year_ago_change_only(self):
        pts = [["2026-12-08", -10.0], ["2026-12-09", 90.0]]
        comp = comparison(pts, "up", (["2026-12-09", 110.0], ["2025-12-09", 100.0]))
        self.assertEqual(headline(pts, "up", "daily", comp=comp), "+10,0 % ggü. Vorjahr")

    def test_improving_topic_states_the_year_ago_change(self):
        pts = [["2021", 164646.0], ["2024", 217277.0], ["2025", 212335.0]]
        comp = comparison(pts, "up")
        self.assertEqual(comp["direction"], "better")
        self.assertEqual(headline(pts, "up", "yearly", 0, "", comp=comp), "−2,3 % ggü. Vorjahr")

    def test_projection_still_wins_over_improving(self):
        pts = [["2024", 40.0], ["2025", 35.9]]
        comp = comparison(pts, "up")
        self.assertEqual(comp["direction"], "better")
        self.assertEqual(headline(pts, "up", "yearly", 1, "", [["2025", 35.9], ["2070", 50.2]], comp),
                         "Prognose 2070: 50,2")

    def test_worsening_topic_keeps_the_long_term_rules(self):
        pts = [["2021", 164646.0], ["2024", 200000.0], ["2025", 212335.0]]
        comp = comparison(pts, "up")
        self.assertEqual(comp["direction"], "worse")
        self.assertEqual(headline(pts, "up", "yearly", 0, "", comp=comp), "+29 % seit dem Tief 2021")

    def test_empty(self):
        self.assertIsNone(headline([], "up", "yearly"))

    def test_record_needs_latest_to_worsen(self):
        pts = [["2010", 50.0], ["2018", 40.0], ["2026", 30.0]]
        self.assertEqual(headline(pts, "up", "yearly"), "Aktuell 30,0")

    def test_streak_needs_consecutive_periods(self):
        pts = [["2020-01", 100.0], ["2021-01", 101.0], ["2022-01", 102.0], ["2023-01", 103.0]]
        self.assertEqual(headline(pts, "up", "monthly"), "Aktuell 103,0")

    def test_unchanged_fallback(self):
        pts = [["2025", 100.0], ["2026", 100.2]]
        self.assertEqual(headline(pts, "up", "yearly", comp=comparison(pts, "up")), "Unverändert ggü. Vorjahr")

    def test_peak_uses_latest_tie(self):
        pts = [["2015", 100.0], ["2020", 100.0], ["2026", 80.0]]
        self.assertEqual(headline(pts, "down", "yearly"), "−20 % seit dem Hoch 2020")


class YearBackTest(unittest.TestCase):
    def test_year_back(self):
        from fetch.compare import year_back
        self.assertEqual(year_back(date(2025, 3, 1)), date(2024, 3, 1))
        self.assertEqual(year_back(date(2024, 2, 29)), date(2023, 2, 28))


if __name__ == "__main__":
    unittest.main()
