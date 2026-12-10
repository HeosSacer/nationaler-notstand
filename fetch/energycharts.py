"""Energy-Charts (Fraunhofer ISE) public power. Free, no key, CC BY 4.0."""
from collections import defaultdict
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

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


def fetch_window(start, end, get=get_json):
    return get(f"{BASE}?country=de&start={start.isoformat()}&end={end.isoformat()}")


def group_values(js):
    """[(Berlin datetime, {group: MW})] per 15-minute step; missing values count as 0."""
    by_name = {p["name"]: p["data"] for p in js["production_types"]}
    rows = []
    for i, ts in enumerate(js["unix_seconds"]):
        row = {}
        for group, names in GROUPS.items():
            row[group] = sum(max(by_name[n][i] or 0.0, 0.0)
                             for n in names if n in by_name and i < len(by_name[n]))
        rows.append((datetime.fromtimestamp(ts, BERLIN), row))
    return rows


def hourly(rows):
    """Hourly mean in GW per group: {group: [['YYYY-MM-DDTHH:00', GW], ...]}."""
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


def strommix(today=None, get=get_json):
    end = (today or date.today()) - timedelta(days=1)  # last full day
    now_rows = group_values(fetch_window(end - timedelta(days=29), end, get))
    prev_end = end - timedelta(days=365)
    prev_rows = group_values(fetch_window(prev_end - timedelta(days=29), prev_end, get))
    week = [(w, r) for w, r in now_rows if w.date() > end - timedelta(days=7)]
    stacks = [{"name": g, "kind": "stack", "points": pts} for g, pts in hourly(week).items()]
    share = {"name": "Fossiler Anteil (Tagesmittel)", "kind": "actual",
             "points": [p for p in daily_fossil_share(now_rows) if p[1] is not None]}
    return Fetched(series=[share] + stacks,
                   pair=([end.isoformat(), fossil_share(now_rows)],
                         [prev_end.isoformat(), fossil_share(prev_rows)]))
