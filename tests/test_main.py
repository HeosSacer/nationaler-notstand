# tests/test_main.py
import json
import tempfile
import unittest
from datetime import date
from pathlib import Path

from fetch.main import run
from fetch.model import Fetched, Topic

TODAY, T1, T2 = date(2026, 12, 10), "2026-12-10T05:00:00Z", "2026-12-11T05:00:00Z"


def good():
    return Fetched(series=[{"name": "", "kind": "actual", "points": [["2025", 100.0], ["2026", 120.0]]}])


def down():
    raise RuntimeError("Quelle down")


def topic(id, fetch, group="Wirtschaft", needs=None):
    return Topic(id=id, group=group, title=id.title(), unit="Index", frequency="yearly", worse="up",
                 source={"name": "Test", "dataset": "t", "url": "https://example.org", "license": "CC BY 4.0"},
                 value_range=(0, 1000), stale_after_days=900, fetch=fetch, needs=needs)


def daily_topic(id, fetch):
    return Topic(id=id, group="Energie", title=id.title(), unit="€/MWh", frequency="daily", worse="up",
                 source={"name": "Test", "dataset": "t", "url": "https://example.org", "license": "CC BY 4.0"},
                 value_range=(-500, 1500), stale_after_days=7, fetch=fetch)


def thirty_day_mean(pair):
    points = [["2026-12-08", 41.0], ["2026-12-09", 39.0]]
    return lambda: Fetched(series=[{"name": "", "kind": "actual", "points": points}], pair=pair, window_days=30)


class RunTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.out = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def read(self, name):
        return json.loads((self.out / name).read_text(encoding="utf-8"))

    def test_writes_topic_and_index(self):
        index = run(self.out, [topic("a", good)], today=TODAY, now=T1, env={})
        doc = self.read("a.json")
        self.assertEqual(doc["comparison"]["direction"], "worse")
        self.assertEqual(doc["headline"], "+20 % seit dem Tief 2025")
        self.assertEqual((doc["last_ok"], doc["error"], doc["stale"]), (T1, None, False))
        self.assertEqual(index["level"]["level"], 5)
        self.assertEqual(index["healthy"], 1)
        self.assertEqual(self.read("index.json")["topics"][0]["spark"], [["2025", 100.0], ["2026", 120.0]])
        self.assertEqual(index["topics"][0]["source"]["url"], "https://example.org")  # a missing topic file still shows its source

    def test_failure_keeps_old_data(self):
        run(self.out, [topic("a", good)], today=TODAY, now=T1, env={})
        run(self.out, [topic("a", down)], today=TODAY, now=T2, env={})
        doc = self.read("a.json")
        self.assertEqual(doc["series"][0]["points"], [["2025", 100.0], ["2026", 120.0]])
        self.assertEqual((doc["last_ok"], doc["fetched_at"]), (T1, T2))
        self.assertIn("Quelle down", doc["error"])

    def test_validation_failure_keeps_old_data(self):
        run(self.out, [topic("a", good)], today=TODAY, now=T1, env={})
        bad = lambda: Fetched(series=[{"name": "", "kind": "actual", "points": [["2026", 5000.0]]}])
        run(self.out, [topic("a", bad)], today=TODAY, now=T2, env={})
        doc = self.read("a.json")
        self.assertIn("außerhalb", doc["error"])
        self.assertEqual(doc["series"][0]["points"][-1], ["2026", 120.0])

    def test_one_failure_does_not_stop_others(self):
        index = run(self.out, [topic("a", down), topic("b", good)], today=TODAY, now=T1, env={})
        self.assertEqual(self.read("a.json")["series"], [])
        self.assertIsNone(self.read("b.json")["error"])
        self.assertEqual(index["healthy"], 1)
        self.assertEqual(index["level"]["total"], 1)

    def test_topic_needing_a_secret_is_skipped(self):
        index = run(self.out, [topic("gas", good, needs="AGSI_KEY")], today=TODAY, now=T1, env={})
        self.assertFalse((self.out / "gas.json").exists())
        self.assertEqual(index["topics"], [])

    def test_index_orders_by_group(self):
        topics = [topic("s", good, group="Sicherheit"), topic("e", good, group="Energie")]
        index = run(self.out, topics, today=TODAY, now=T1, env={})
        self.assertEqual([t["id"] for t in index["topics"]], ["e", "s"])

    def test_only_some_topics_still_indexes_all(self):
        topics = [topic("a", good), topic("b", good)]
        run(self.out, topics, today=TODAY, now=T1, env={})
        index = run(self.out, topics, today=TODAY, now=T2, env={}, only={"a"})
        self.assertEqual([t["id"] for t in index["topics"]], ["a", "b"])
        self.assertEqual(self.read("a.json")["fetched_at"], T2)
        self.assertEqual(self.read("b.json")["fetched_at"], T1)

    def test_bad_old_file_does_not_abort_the_run(self):
        (self.out / "a.json").write_text("[1, 2, 3]", encoding="utf-8")
        (self.out / "b.json").write_text('{"id": "b", "group": "Gibt es nicht", "series": 5}', encoding="utf-8")
        index = run(self.out, [topic("a", down), topic("b", down), topic("c", good)], today=TODAY, now=T1, env={})
        self.assertEqual([t["id"] for t in index["topics"]], ["a", "b", "c"])
        self.assertEqual(self.read("b.json")["group"], "Wirtschaft")
        self.assertTrue((self.out / "index.json").exists())

    def test_failure_refreshes_metadata_from_catalogue(self):
        run(self.out, [topic("a", good)], today=TODAY, now=T1, env={})
        renamed = topic("a", down)
        renamed.title, renamed.label = "Neuer Titel", "Ersatzgröße"
        index = run(self.out, [renamed], today=TODAY, now=T2, env={})
        self.assertEqual((index["topics"][0]["title"], index["topics"][0]["label"]), ("Neuer Titel", "Ersatzgröße"))
        self.assertEqual(self.read("a.json")["series"][0]["points"][-1], ["2026", 120.0])

    def test_window_topic_compares_its_pair_and_says_so(self):
        pair = (["2026-12-09", 40.0], ["2025-12-09", 50.0])
        index = run(self.out, [daily_topic("p", thirty_day_mean(pair))], today=TODAY, now=T1, env={})
        row = index["topics"][0]
        self.assertEqual(row["window_days"], 30)
        self.assertEqual(row["latest"], ["2026-12-09", 40.0])
        self.assertEqual(row["previous"], ["2025-12-09", 50.0])
        self.assertEqual(row["direction"], "better")
        self.assertEqual(self.read("p.json")["comparison"]["window_days"], 30)

    def test_window_topic_without_pair_does_not_fall_back_to_single_days(self):
        index = run(self.out, [daily_topic("p", thirty_day_mean(None))], today=TODAY, now=T1, env={})
        row = index["topics"][0]
        self.assertIsNone(row["direction"])
        self.assertIsNone(row["window_days"])
        self.assertIsNone(self.read("p.json")["comparison"])

    def test_topic_without_window_has_no_window_days(self):
        index = run(self.out, [topic("a", good)], today=TODAY, now=T1, env={})
        self.assertIsNone(index["topics"][0]["window_days"])

    def test_secondary_series_is_validated(self):
        def broken():
            fetched = good()
            fetched.series.append({"name": "Projektion", "kind": "projection", "points": [["2030", float("nan")]]})
            return fetched

        run(self.out, [topic("a", broken)], today=TODAY, now=T1, env={})
        doc = self.read("a.json")
        self.assertIn("Projektion: kein Zahlenwert", doc["error"])
        self.assertEqual(doc["series"], [])


if __name__ == "__main__":
    unittest.main()
