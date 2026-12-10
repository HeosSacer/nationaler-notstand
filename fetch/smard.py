"""SMARD (Bundesnetzagentur) chart data. Free, no key, CC BY 4.0."""
from datetime import datetime
from zoneinfo import ZoneInfo

from fetch.http import get_json

BASE = "https://www.smard.de/app/chart_data"
BERLIN = ZoneInfo("Europe/Berlin")


def day_of(ms):
    return datetime.fromtimestamp(ms / 1000, BERLIN).date().isoformat()


def parse_chunk(js):
    return [[day_of(ts), float(value)] for ts, value in js["series"] if value is not None]


def daily(filter_id, region="DE", since_year=2019, get=get_json):
    """Daily values from SMARD's yearly 'day' files, oldest first."""
    stamps = get(f"{BASE}/{filter_id}/{region}/index_day.json")["timestamps"]
    points = {}
    for ts in stamps:
        if datetime.fromtimestamp(ts / 1000, BERLIN).year < since_year:
            continue
        for day, value in parse_chunk(get(f"{BASE}/{filter_id}/{region}/{filter_id}_{region}_day_{ts}.json")):
            points[day] = value
    return [[day, points[day]] for day in sorted(points)]
