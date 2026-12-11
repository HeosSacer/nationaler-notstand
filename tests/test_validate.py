import unittest
from datetime import date

from fetch.validate import check, is_stale, period_end


class CheckTest(unittest.TestCase):
    def test_good_data(self):
        self.assertEqual(check([["2025", 1.0], ["2026", 2.0]], (0, 10)), [])

    def test_empty(self):
        self.assertEqual(check([], (0, 10)), ["keine Datenpunkte"])

    def test_order_and_duplicates(self):
        self.assertIn("Perioden nicht aufsteigend oder doppelt", check([["2026", 1.0], ["2025", 2.0]], (0, 10)))
        self.assertIn("Perioden nicht aufsteigend oder doppelt", check([["2025", 1.0], ["2025", 2.0]], (0, 10)))

    def test_not_a_number(self):
        errors = check([["2025", float("nan")], ["2026", "x"]], (0, 10))
        self.assertTrue(any(e.startswith("kein Zahlenwert bei 2025") for e in errors))

    def test_infinity_is_not_a_number(self):
        for bad in (float("inf"), float("-inf")):
            with self.subTest(bad):
                errors = check([["2025", bad]], (float("-inf"), float("inf")))
                self.assertIn("kein Zahlenwert bei 2025", errors)

    def test_range(self):
        self.assertEqual(check([["2025", 1.0], ["2026", 50.0]], (0, 10)), ["Wert außerhalb 0 bis 10 bei 2026"])

    def test_jump_against_previous_run(self):
        errors = check([["2025", 160.0]], (0, 1000), previous=[["2025", 100.0]])
        self.assertEqual(errors, ["Sprung über 50 % bei 2025: 100.0 → 160.0"])

    def test_small_values_skip_jump_check(self):
        self.assertEqual(check([["2025", 0.9]], (-5, 25), previous=[["2025", 0.5]]), [])


class StaleTest(unittest.TestCase):
    def test_period_end(self):
        self.assertEqual(period_end("2024"), date(2024, 12, 31))
        self.assertEqual(period_end("2026-Q2"), date(2026, 6, 30))
        self.assertEqual(period_end("2026-02"), date(2026, 2, 28))
        self.assertEqual(period_end("2026-12"), date(2026, 12, 31))
        self.assertEqual(period_end("2026-12-10"), date(2026, 12, 10))
        self.assertEqual(period_end("2026-12-10T05:00"), date(2026, 12, 10))

    def test_is_stale(self):
        today = date(2026, 12, 10)
        self.assertFalse(is_stale([["2026-10", 1.0]], 120, today))
        self.assertTrue(is_stale([["2026-06", 1.0]], 120, today))
        self.assertTrue(is_stale([], 120, today))


if __name__ == "__main__":
    unittest.main()
