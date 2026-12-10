# tests/test_topics.py
import unittest

from fetch.topics import TOPICS

GROUPS = {"Energie", "Wirtschaft", "Arbeit", "Demografie & Rente", "Migration", "Sicherheit"}


class CatalogueTest(unittest.TestCase):
    def test_catalogue(self):
        self.assertEqual(len(TOPICS), 15)
        self.assertEqual(len({t.id for t in TOPICS}), 15)
        for t in TOPICS:
            with self.subTest(t.id):
                self.assertIn(t.group, GROUPS)
                self.assertIn(t.worse, ("up", "down"))
                self.assertIn(t.frequency, ("daily", "monthly", "quarterly", "yearly"))
                self.assertLess(t.value_range[0], t.value_range[1])
                self.assertTrue(t.source["url"].startswith("https://"))
                self.assertTrue(callable(t.fetch))


if __name__ == "__main__":
    unittest.main()
