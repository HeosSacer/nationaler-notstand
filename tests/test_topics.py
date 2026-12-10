# tests/test_topics.py
import unittest
from datetime import date, timedelta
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


class ThirtyDayMeanTest(unittest.TestCase):
    def test_strompreis_labels_its_30_day_comparison(self):
        points, day = [], date(2025, 1, 1)
        while day <= date(2026, 1, 31):
            points.append([day.isoformat(), 20.0 if day.year == 2026 else 10.0])
            day += timedelta(days=1)
        with mock.patch.object(topics.smard, "daily", return_value=points):
            fetched = topics.strompreis()
        self.assertEqual(fetched.window_days, 30)
        self.assertEqual(fetched.pair, (["2026-01-31", 20.0], ["2025-01-31", 10.0]))

    def test_units_name_the_30_day_comparison(self):
        units = {t.id: t.unit for t in TOPICS}
        self.assertEqual(units["strompreis"],
                         "Day-Ahead-Großhandelspreis je Liefertag, Tagesmittel in €/MWh · Vergleich: 30-Tage-Mittel")
        self.assertEqual(units["strommix"],
                         "Anteil fossiler Kraftwerke an der öffentlichen Nettostromerzeugung"
                         " · Vergleich: 30-Tage-Mittel · Grafik: letzte 7 Tage in GW")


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
