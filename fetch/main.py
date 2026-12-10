"""Fetch every topic, check it, write web/data/<id>.json and web/data/index.json."""
import argparse
import json
import os
import sys
from datetime import date, datetime, timezone
from pathlib import Path

from fetch import compare, validate

GROUP_ORDER = ["Energie", "Wirtschaft", "Arbeit", "Demografie & Rente", "Migration", "Sicherheit"]
SPARK_POINTS = {"daily": 30, "monthly": 60, "quarterly": 24, "yearly": 30}
TOPIC_KEYS = ("id", "group", "title", "unit", "frequency", "worse", "suffix", "decimals", "label", "source")


def load(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        return None


def write(path, doc):
    path.write_text(json.dumps(doc, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")


def main_points(doc):
    return doc["series"][0]["points"] if doc and doc.get("series") else []


def build(topic, fetched, now, today):
    points = fetched.series[0]["points"]
    comp = compare.comparison(points, topic.worse, fetched.pair)
    projection = next((s["points"] for s in fetched.series if s["kind"] == "projection"), None)
    doc = {key: getattr(topic, key) for key in TOPIC_KEYS}
    doc.update(series=fetched.series, facts=fetched.facts, comparison=comp,
               headline=compare.headline(points, topic.worse, topic.frequency, topic.decimals,
                                         topic.suffix, projection, comp),
               fetched_at=now, last_ok=now, error=None,
               stale=validate.is_stale(points, topic.stale_after_days, today))
    return doc


def run_topic(topic, out_dir, now, today):
    path = out_dir / f"{topic.id}.json"
    old = load(path)
    try:
        fetched = topic.fetch()
        errors = validate.check(fetched.series[0]["points"], topic.value_range, main_points(old))
        if errors:
            raise ValueError("; ".join(errors))
        doc = build(topic, fetched, now, today)
    except Exception as exc:  # one broken source must never stop the others
        doc = old or {**{key: getattr(topic, key) for key in TOPIC_KEYS}, "series": [], "facts": [],
                      "comparison": None, "headline": None, "last_ok": None}
        doc.update(fetched_at=now, error=f"{type(exc).__name__}: {exc}"[:300],
                   stale=validate.is_stale(main_points(doc), topic.stale_after_days, today))
    write(path, doc)
    return doc


def summary(doc):
    points = main_points(doc)
    comp = doc.get("comparison")
    return {"id": doc["id"], "group": doc["group"], "title": doc["title"], "unit": doc["unit"],
            "suffix": doc.get("suffix", ""), "decimals": doc.get("decimals", 1), "label": doc.get("label"),
            "latest": comp["latest"] if comp else (points[-1] if points else None),
            "previous": comp["previous"] if comp else None,
            "direction": comp["direction"] if comp else None,
            "stale": doc.get("stale", True), "error": doc.get("error"),
            "spark": points[-SPARK_POINTS.get(doc.get("frequency"), 30):]}


def build_index(docs, now):
    rows = sorted((summary(d) for d in docs), key=lambda r: GROUP_ORDER.index(r["group"]))
    return {"generated_at": now,
            "level": compare.alert_level([r["direction"] for r in rows]),
            "healthy": sum(1 for r in rows if not r["error"] and not r["stale"]),
            "topics": rows}


def run(out_dir, topics, today=None, now=None, env=os.environ, only=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    today = today or date.today()
    now = now or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    enabled = [t for t in topics if not t.needs or env.get(t.needs)]
    for topic in enabled:
        if not only or topic.id in only:
            run_topic(topic, out_dir, now, today)
    docs = [d for d in (load(out_dir / f"{t.id}.json") for t in enabled) if d]
    index = build_index(docs, now)
    write(out_dir / "index.json", index)
    return index


def cli():
    from fetch.topics import TOPICS
    parser = argparse.ArgumentParser(description="Fetch all dashboard topics.")
    parser.add_argument("--out", default="web/data")
    parser.add_argument("--only", nargs="*", help="topic ids to refresh; the index always covers all")
    args = parser.parse_args()
    index = run(Path(args.out), TOPICS, only=set(args.only) if args.only else None)
    for row in index["topics"]:
        state = "STALE " if row["stale"] else ""
        print(f"{row['id']:18} {row['direction'] or '-':8} {state}{row['error'] or 'ok'}")
    level = index["level"]
    print(f"Notstandsstufe {level['level']} ({level['worse']} von {level['total']} schlechter)")
    return 1 if index["topics"] and all(r["error"] for r in index["topics"]) else 0


if __name__ == "__main__":
    sys.exit(cli())
