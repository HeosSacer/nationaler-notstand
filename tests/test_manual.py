# tests/test_manual.py
import unittest

from fetch import manual


class ManualTest(unittest.TestCase):
    def test_rente(self):
        fetched = manual.rente()
        points = fetched.series[0]["points"]
        self.assertGreaterEqual(len(points), 5)
        self.assertEqual([p for p, _ in points], sorted(p for p, _ in points))
        self.assertTrue(all(30 < v < 250 for _, v in points))
        self.assertTrue(any(k.startswith("Rentenniveau") for k, _ in fetched.facts))
        self.assertTrue(manual.source_url("rente.csv").startswith("https://"))

    def test_kriminalitaet(self):
        fetched = manual.kriminalitaet()
        points = fetched.series[0]["points"]
        self.assertGreaterEqual(len(points), 5)
        self.assertTrue(all(50_000 < v < 500_000 for _, v in points))
        self.assertTrue(any(k.startswith("Straftaten insgesamt") for k, _ in fetched.facts))


if __name__ == "__main__":
    unittest.main()
