# tests/test_topics.py
import unittest
from unittest import mock

from fetch import topics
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


class AltenquotientTest(unittest.TestCase):
    def test_empty_projection_is_an_error(self):
        actual = [["2024", 35.2], ["2025", 35.9]]
        with mock.patch.object(topics.eurostat, "series", side_effect=[actual, []]):
            with self.assertRaises(ValueError):
                topics.altenquotient()

    def test_projection_starts_at_last_actual(self):
        actual = [["2024", 35.2], ["2025", 35.9]]
        projection = [["2025", 36.0], ["2030", 40.1], ["2070", 50.2]]
        with mock.patch.object(topics.eurostat, "series", side_effect=[actual, projection]):
            fetched = topics.altenquotient()
        self.assertEqual(fetched.series[1]["points"], [["2025", 35.9], ["2030", 40.1], ["2070", 50.2]])

    def test_honest_labels(self):
        labels = {t.id: t.label for t in TOPICS}
        self.assertEqual(labels["industriejobs"], "Ersatzgröße für Entlassungen")
        self.assertEqual(labels["bildung_herkunft"], "Bestand, keine Zuzüge")


if __name__ == "__main__":
    unittest.main()
