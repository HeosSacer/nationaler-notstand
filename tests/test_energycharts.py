import json
import unittest
from datetime import date, datetime
from pathlib import Path

from fetch import energycharts
from fetch.energycharts import BERLIN

FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "energycharts_2days.json").read_text())
ALL_TYPES = [n for names in energycharts.GROUPS.values() for n in names if n not in energycharts.OPTIONAL]


def synthetic(start, days, values):
    """Energy-Charts-shaped response: 15-minute steps from Berlin midnight of `start`, constant MW per type."""
    t0 = int(datetime(start.year, start.month, start.day, tzinfo=BERLIN).timestamp())
    stamps = [t0 + 900 * i for i in range(days * 96)]
    types = {n: 0.0 for n in ALL_TYPES}
    types.update(values)
    return {"unix_seconds": stamps,
            "production_types": [{"name": n, "data": [v] * len(stamps)} for n, v in types.items()]}


EXCLUDED = {"Load": 99_999.0, "Hydro pumped storage consumption": -5_000.0, "Cross border electricity trading": 7_000.0}
NOW = {"Fossil gas": 30_000.0, "Wind onshore": 60_000.0, "Others": 10_000.0, **EXCLUDED}       # 30 % fossil
BEFORE = {"Fossil hard coal": 50_000.0, "Solar": 40_000.0, "Waste": 10_000.0, **EXCLUDED}     # 50 % fossil


class GroupValuesTest(unittest.TestCase):
    def test_fixture_groups(self):
        rows = energycharts.group_values(FIXTURE)
        self.assertEqual(len(rows), 192)
        when, first = rows[0]
        self.assertEqual(when.isoformat(), "2025-11-01T00:00:00+01:00")
        self.assertEqual({k: round(v, 1) for k, v in first.items()},
                         {"Erneuerbar": 30481.8, "Fossil": 9044.5, "Sonstige": 2344.5})

    def test_excluded_series_do_not_count(self):
        rows = energycharts.group_values(synthetic(date(2025, 11, 3), 1, NOW))
        self.assertEqual(rows[0][1], {"Erneuerbar": 60_000.0, "Fossil": 30_000.0, "Sonstige": 10_000.0})

    def test_missing_type_raises(self):
        js = synthetic(date(2025, 11, 3), 1, NOW)
        js["production_types"] = [p for p in js["production_types"] if p["name"] != "Fossil gas"]
        with self.assertRaises(ValueError):
            energycharts.group_values(js)

    def test_optional_type_may_be_missing(self):
        js = synthetic(date(2025, 11, 3), 1, NOW)
        self.assertNotIn("Nuclear", [p["name"] for p in js["production_types"]])
        self.assertEqual(len(energycharts.group_values(js)), 96)

    def test_null_or_short_steps_are_skipped(self):
        js = synthetic(date(2025, 11, 3), 1, NOW)
        for p in js["production_types"]:
            if p["name"] == "Solar":
                p["data"][0] = None
            if p["name"] == "Wind offshore":
                p["data"] = p["data"][:90]
        rows = energycharts.group_values(js)
        self.assertEqual(len(rows), 89)  # step 0 null, steps 90-95 past the end of Wind offshore


class SharesTest(unittest.TestCase):
    def test_fixture_shares(self):
        rows = energycharts.group_values(FIXTURE)
        self.assertEqual(energycharts.fossil_share(rows), 24.6)
        self.assertEqual(energycharts.daily_fossil_share(rows), [["2025-11-01", 18.3], ["2025-11-02", 32.2]])

    def test_hourly_means_in_gw(self):
        hours = energycharts.hourly(energycharts.group_values(FIXTURE))
        self.assertEqual(len(hours["Fossil"]), 48)
        self.assertEqual(hours["Fossil"][0], ["2025-11-01T00:00", 8.88])
        self.assertEqual(hours["Erneuerbar"][0], ["2025-11-01T00:00", 30.39])

    def test_window_share_needs_coverage(self):
        rows = energycharts.group_values(synthetic(date(2025, 11, 3), 14, NOW))
        self.assertIsNone(energycharts.window_share(rows, 30))
        rows = energycharts.group_values(synthetic(date(2025, 11, 3), 15, NOW))
        self.assertEqual(energycharts.window_share(rows, 30), 30.0)


class StrommixTest(unittest.TestCase):
    def test_windows_and_values(self):
        asked = []

        def get(url):
            asked.append(url)
            if "start=2025-11-03" in url:
                return synthetic(date(2025, 11, 3), 30, NOW)
            return synthetic(date(2024, 11, 3), 30, BEFORE)

        fetched = energycharts.strommix(today=date(2025, 12, 3), get=get)
        self.assertEqual(asked, [f"{energycharts.BASE}?country=de&start=2025-11-03&end=2025-12-02",
                                 f"{energycharts.BASE}?country=de&start=2024-11-03&end=2024-12-02"])
        self.assertEqual(fetched.pair, (["2025-12-02", 30.0], ["2024-12-02", 50.0]))
        self.assertEqual(fetched.window_days, 30)
        self.assertEqual(fetched.series[0]["kind"], "actual")
        self.assertEqual(fetched.series[0]["points"][-1], ["2025-12-02", 30.0])
        self.assertEqual(len(fetched.series[0]["points"]), 30)
        self.assertEqual([s["name"] for s in fetched.series[1:]], ["Erneuerbar", "Fossil", "Sonstige"])
        self.assertTrue(all(s["kind"] == "stack" for s in fetched.series[1:]))
        self.assertEqual(len(fetched.series[2]["points"]), 7 * 24)
        self.assertEqual(fetched.series[2]["points"][-1], ["2025-12-02T23:00", 30.0])

    def test_current_window_is_30_days(self):
        asked = []

        def get(url):
            asked.append(url)
            return synthetic(date(2024, 1, 1), 1, NOW)  # too little data: only URLs matter here

        with self.assertRaises(ValueError):
            energycharts.strommix(today=date(2025, 3, 2), get=get)
        self.assertEqual(asked, [f"{energycharts.BASE}?country=de&start=2025-01-31&end=2025-03-01"])

    def test_missing_year_ago_gives_no_pair(self):
        def get(url):
            if "start=2025-11-03" in url:
                return synthetic(date(2025, 11, 3), 30, NOW)
            return {"unix_seconds": [], "production_types": synthetic(date(2024, 11, 3), 1, BEFORE)["production_types"]}

        fetched = energycharts.strommix(today=date(2025, 12, 3), get=get)
        self.assertIsNone(fetched.pair)

    def test_empty_current_window_raises(self):
        def get(url):
            return {"unix_seconds": [], "production_types": synthetic(date(2025, 11, 3), 1, NOW)["production_types"]}

        with self.assertRaises(ValueError):
            energycharts.strommix(today=date(2025, 12, 3), get=get)


if __name__ == "__main__":
    unittest.main()
