# tests/test_smard.py
import unittest

from fetch import smard

STAMPS = [1704063600000, 1735686000000, 1767222000000]  # 2024-01-01, 2025-01-01, 2026-01-01 (Berlin)
DAY = 86_400_000


class SmardTest(unittest.TestCase):
    def test_day_of_uses_berlin_time(self):
        self.assertEqual(smard.day_of(1767222000000), "2026-01-01")

    def test_daily_reads_chunks_since_year(self):
        responses = {f"{smard.BASE}/4169/DE/index_day.json": {"timestamps": STAMPS}}
        for ts in STAMPS:
            responses[f"{smard.BASE}/4169/DE/4169_DE_day_{ts}.json"] = {
                "series": [[ts, 50.0], [ts + DAY, None], [ts + 2 * DAY, 60.0]]}
        asked = []

        def get(url):
            asked.append(url)
            return responses[url]

        points = smard.daily(4169, since_year=2025, get=get)
        self.assertEqual(points, [["2025-01-01", 50.0], ["2025-01-03", 60.0],
                                  ["2026-01-01", 50.0], ["2026-01-03", 60.0]])
        self.assertNotIn(f"{smard.BASE}/4169/DE/4169_DE_day_{STAMPS[0]}.json", asked)


if __name__ == "__main__":
    unittest.main()
