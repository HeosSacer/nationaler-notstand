# tests/test_energycharts.py
import json
import unittest
from datetime import date
from pathlib import Path

from fetch import energycharts

FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "energycharts_2days.json").read_text())


class EnergyChartsTest(unittest.TestCase):
    def test_group_values(self):
        rows = energycharts.group_values(FIXTURE)
        self.assertEqual(len(rows), 192)
        self.assertEqual(set(rows[0][1]), {"Erneuerbar", "Fossil", "Sonstige"})
        self.assertTrue(all(v >= 0 for _, r in rows for v in r.values()))

    def test_hourly_means_in_gw(self):
        hours = energycharts.hourly(energycharts.group_values(FIXTURE))
        self.assertEqual(len(hours["Fossil"]), 48)
        self.assertEqual(hours["Fossil"][0][0], "2025-11-01T00:00")
        self.assertTrue(all(0 <= v < 100 for _, v in hours["Erneuerbar"]))

    def test_shares(self):
        rows = energycharts.group_values(FIXTURE)
        share = energycharts.fossil_share(rows)
        self.assertTrue(5 < share < 95)
        daily = energycharts.daily_fossil_share(rows)
        self.assertEqual([d for d, _ in daily], ["2025-11-01", "2025-11-02"])

    def test_strommix(self):
        fetched = energycharts.strommix(today=date(2025, 11, 3), get=lambda url: FIXTURE)
        self.assertEqual(fetched.series[0]["kind"], "actual")
        self.assertEqual([s["name"] for s in fetched.series[1:]], ["Erneuerbar", "Fossil", "Sonstige"])
        self.assertTrue(all(s["kind"] == "stack" for s in fetched.series[1:]))
        latest, previous = fetched.pair
        self.assertEqual((latest[0], previous[0]), ("2025-11-02", "2024-11-02"))


if __name__ == "__main__":
    unittest.main()
