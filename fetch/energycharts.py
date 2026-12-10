"""Energy-Charts (Fraunhofer ISE) public power. Free, no key, CC BY 4.0."""
from collections import defaultdict
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from fetch.compare import year_back
from fetch.http import get_json
from fetch.model import Fetched

BASE = "https://api.energy-charts.info/public_power"
BERLIN = ZoneInfo("Europe/Berlin")
GROUPS = {
    "Erneuerbar": ["Hydro Run-of-River", "Biomass", "Geothermal", "Hydro water reservoir",
                   "Wind offshore", "Wind onshore", "Solar"],
    "Fossil": ["Fossil brown coal / lignite", "Fossil hard coal", "Fossil oil",
               "Fossil coal-derived gas", "Fossil gas"],
    "Sonstige": ["Hydro pumped storage", "Others", "Waste", "Nuclear"],
}
OPTIONAL = {"Nuclear"}  # off the grid since April 2023; kept for windows that still report it
MIN_COVERAGE = 0.5      # share of 15-minute steps a 30-day window needs to count


def fetch_window(start, end, get=get_json):
    return get(f"{BASE}?country=de&start={start.isoformat()}&end={end.isoformat()}")


def group_values(js):
    """[(Berlin datetime, {group: MW})] for every complete 15-minute step.

    A step where an expected production type is null or past the end of its array is
    incomplete (this happens at the edges of fresh data) and is skipped, never counted
    as zero. A missing expected type (renamed or dropped by the API) raises ValueError."""
    by_name = {p["name"]: p["data"] for p in js["production_types"]}
    missing = [n for names in GROUPS.values() for n in names if n not in by_name and n not in OPTIONAL]
    if missing:
        raise ValueError(f"Energy-Charts: Erzeugungsart fehlt: {', '.join(missing)}")
    rows = []
    for i, ts in enumerate(js["unix_seconds"]):
        row = {}
        for group, names in GROUPS.items():
            values = [by_name[n][i] if i < len(by_name[n]) else None for n in names if n in by_name]
            if any(v is None for v in values):
                break
            row[group] = sum(max(v, 0.0) for v in values)
        else:
            rows.append((datetime.fromtimestamp(ts, BERLIN), row))
    return rows


def hourly(rows):
    """Hourly mean in GW per group: {group: [['YYYY-MM-DDTHH:00', GW], ...]}."""
    # On the autumn DST day the repeated 02:00 hour merges into one key (24 points, not 25).
    acc = {group: defaultdict(list) for group in GROUPS}
    for when, row in rows:
        key = when.strftime("%Y-%m-%dT%H:00")
        for group, value in row.items():
            acc[group][key].append(value)
    return {group: [[k, round(sum(v) / len(v) / 1000, 2)] for k, v in sorted(acc[group].items())]
            for group in GROUPS}


def fossil_share(rows):
    total = sum(sum(row.values()) for _, row in rows)
    fossil = sum(row["Fossil"] for _, row in rows)
    return round(100 * fossil / total, 1) if total else None


def daily_fossil_share(rows):
    by_day = defaultdict(list)
    for when, row in rows:
        by_day[when.date().isoformat()].append((when, row))
    return [[day, fossil_share(day_rows)] for day, day_rows in sorted(by_day.items())]


def window_share(rows, days):
    """Fossil share of a window, or None when under MIN_COVERAGE of its steps are complete."""
    if len(rows) < MIN_COVERAGE * days * 96:
        return None
    return fossil_share(rows)


def strommix(today=None, get=get_json):
    end = (today or datetime.now(BERLIN).date()) - timedelta(days=1)  # last full Berlin day
    now_rows = group_values(fetch_window(end - timedelta(days=29), end, get))
    now_share = window_share(now_rows, 30)
    if now_share is None:
        raise ValueError("Energy-Charts: zu wenige vollständige Daten in den letzten 30 Tagen")
    prev_end = year_back(end)
    prev_share = window_share(group_values(fetch_window(prev_end - timedelta(days=29), prev_end, get)), 30)
    week = [(w, r) for w, r in now_rows if w.date() > end - timedelta(days=7)]
    stacks = [{"name": g, "kind": "stack", "points": pts} for g, pts in hourly(week).items()]
    share = {"name": "Fossiler Anteil (Tagesmittel)", "kind": "actual",
             "points": [p for p in daily_fossil_share(now_rows) if p[1] is not None]}
    pair = None
    if prev_share is not None:
        pair = ([end.isoformat(), now_share], [prev_end.isoformat(), prev_share])
    return Fetched(series=[share] + stacks, pair=pair, window_days=30)
