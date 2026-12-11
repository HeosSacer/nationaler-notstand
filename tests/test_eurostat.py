import json
import re
import unittest
from pathlib import Path

from fetch import eurostat

FIXTURES = Path(__file__).parent / "fixtures"

TWO_DIMS = {
    "id": ["geo", "c_birth", "time"],
    "size": [1, 2, 3],
    "dimension": {
        "geo": {"category": {"index": {"DE": 0}}},
        "c_birth": {"category": {"index": {"FOR": 0, "NAT": 1}}},
        "time": {"category": {"index": {"2023": 0, "2024": 1, "2025": 2}}},
    },
    "value": {"0": 30.0, "2": 31.5, "3": 9.0, "4": 9.1, "5": 9.2},
}


class EurostatTest(unittest.TestCase):
    def test_url_repeats_list_filters(self):
        self.assertEqual(
            eurostat.url("edat_lfs_9912", {"geo": "DE", "c_birth": ["A", "B"]}),
            eurostat.BASE + "edat_lfs_9912?geo=DE&c_birth=A&c_birth=B")

    def test_parse_split(self):
        self.assertEqual(eurostat.parse(TWO_DIMS, "c_birth"), {
            "FOR": [["2023", 30.0], ["2025", 31.5]],
            "NAT": [["2023", 9.0], ["2024", 9.1], ["2025", 9.2]],
        })

    def test_parse_list_index_and_values(self):
        js = {"id": ["time"], "size": [2], "dimension": {"time": {"category": {"index": ["2025", "2026"]}}},
              "value": [1.5, None]}
        self.assertEqual(eurostat.parse(js), {None: [["2025", 1.5]]})

    def test_recorded_response(self):
        js = json.loads((FIXTURES / "eurostat_une_rt_m.json").read_text())
        points = eurostat.series("une_rt_m", {}, get=lambda url: js)
        self.assertGreaterEqual(len(points), 12)
        self.assertTrue(all(re.fullmatch(r"\d{4}-\d{2}", p) for p, _ in points))
        self.assertEqual([p for p, _ in points], sorted(p for p, _ in points))
        self.assertTrue(all(1.0 < v < 15.0 for _, v in points))

    def test_fetch_builds_url(self):
        seen = []
        eurostat.fetch("x", {"geo": "DE"}, get=lambda url: seen.append(url) or TWO_DIMS)
        self.assertEqual(seen, [eurostat.BASE + "x?geo=DE"])


if __name__ == "__main__":
    unittest.main()
