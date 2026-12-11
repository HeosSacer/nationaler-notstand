"""Eurostat dissemination API (JSON-stat 2.0). Free, no key, CORS open."""
import urllib.parse

from fetch.http import get_json

BASE = "https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/"


def url(dataset, filters):
    return BASE + dataset + "?" + urllib.parse.urlencode(filters, doseq=True)


def _categories(dimension):
    index = dimension["category"]["index"]
    if isinstance(index, list):
        return dict(enumerate(index))
    return {position: code for code, position in index.items()}


def parse(js, split_by=None):
    """JSON-stat -> {category of split_by (or None): [[period, value], ...]} sorted by period."""
    ids, sizes = js["id"], js["size"]
    strides = [1] * len(ids)
    for i in range(len(ids) - 2, -1, -1):
        strides[i] = strides[i + 1] * sizes[i + 1]
    categories = {d: _categories(js["dimension"][d]) for d in ids}
    time_pos = ids.index("time")
    split_pos = ids.index(split_by) if split_by else None
    values = js.get("value", {})
    items = values.items() if isinstance(values, dict) else enumerate(values)
    out = {}
    for key, value in items:
        if value is None:
            continue
        flat = int(key)
        coords = [(flat // strides[i]) % sizes[i] for i in range(len(ids))]
        group = categories[split_by][coords[split_pos]] if split_by else None
        out.setdefault(group, []).append([categories["time"][coords[time_pos]], float(value)])
    for points in out.values():
        points.sort(key=lambda p: p[0])
    return out


def fetch(dataset, filters, split_by=None, get=get_json):
    return parse(get(url(dataset, filters)), split_by)


def series(dataset, filters, get=get_json):
    """One series. The filters must pin every dimension except time; if they do not,
    periods repeat and validate.check() rejects the result."""
    return fetch(dataset, filters, None, get).get(None, [])
