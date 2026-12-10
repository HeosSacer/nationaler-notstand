# Step 1: keyless dashboard — implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ship the dashboard with the 15 topics that need no API key: Python fetchers, a daily GitHub Action that commits `web/data/*.json`, and the build-free page (alert level, indicator list, chart cards).

**Architecture:** `fetch/` is a standard-library Python package: one module per source, `compare.py` (year-ago comparison, alert level, headlines), `validate.py` (plausibility), `topics.py` (catalogue), `main.py` (runs every topic in isolation and writes JSON). `web/` is plain HTML/CSS/ES modules that render `web/data/index.json` and one JSON per topic with hand-written SVG charts.

**Tech Stack:** Python 3.12 stdlib (`urllib`, `json`, `csv`, `zoneinfo`, `unittest`); vanilla JS modules; self-hosted woff2 fonts (@fontsource 5.3.0); Playwright 1.65.1 (CI) / playwright-core + cached headless shell (local) for the page check; GitHub Actions.

Spec: `docs/superpowers/specs/2026-12-10-nationaler-notstand-design.md`.

## Global Constraints

- Python 3.12, standard library only in `fetch/` and `tests/` (no pip installs).
- Page: no build step, no framework, no chart library, no third-party requests (fonts self-hosted), no cookies, no tracking. German copy only.
- Every number shown comes from a source file; headlines come only from `compare.headline()` templates.
- Colours: `--bg #15171a`, `--panel #1b1e22`, `--ink #ecebe6`, `--mut #a3a9b0`, `--line #33373d`, `--amber #ffb000` (only for "worse" and the latest-value dot); series `--s1 #00a888`, `--s2 #e76624`, `--s3 #338ced` (validated with the dataviz validator, dark surface).
- Repo default branch is `master`. Code goes through a PR; only the data bot commits to `master`.
- All values from JSON are inserted with `textContent` or `esc()`.
- Run every command from the repo root (the worktree).

## File map

| File | Responsibility |
|---|---|
| `fetch/http.py` | `get_json(url, headers=None, timeout=60, retries=3, backoff=2.0, opener=…, sleep=…)`, `FetchError` |
| `fetch/eurostat.py` | `url(dataset, filters)`, `parse(js, split_by=None) -> {cat|None: points}`, `fetch(dataset, filters, split_by=None, get=get_json)`, `series(dataset, filters, get=get_json) -> points` |
| `fetch/smard.py` | `day_of(ms)`, `parse_chunk(js)`, `daily(filter_id, region="DE", since_year=2019, get=get_json) -> points` |
| `fetch/energycharts.py` | `GROUPS`, `fetch_window(start, end, get)`, `group_values(js)`, `hourly(rows)`, `fossil_share(rows)`, `daily_fossil_share(rows)`, `strommix(today=None, get=get_json) -> Fetched` |
| `fetch/model.py` | `Fetched(series, pair=None, facts=[])`, `Topic(...)` dataclasses |
| `fetch/compare.py` | `de`, `signed`, `fmt_period`, `year_ago_pair`, `rolling_pair`, `direction`, `comparison`, `alert_level`, `headline` |
| `fetch/validate.py` | `check(points, value_range, previous=None) -> [str]`, `period_end(period)`, `is_stale(points, stale_after_days, today)` |
| `fetch/manual.py` | `read(name)`, `column(rows, col)`, `rente() -> Fetched`, `kriminalitaet() -> Fetched` |
| `fetch/topics.py` | `TOPICS: list[Topic]` (15 topics) |
| `fetch/main.py` | `run(out_dir, topics, today=None, now=None, env=os.environ) -> index`, CLI `python -m fetch.main --out web/data [--only id …]` |
| `manual/rente.csv`, `manual/pks.csv` | hand-kept yearly data with a source URL per row |
| `web/index.html`, `web/style.css`, `web/app.js`, `web/charts.js`, `web/impressum.html`, `web/fonts/*` | the page |
| `tests/test_*.py`, `tests/fixtures/*.json`, `tests/page_check.mjs` | tests |
| `.github/workflows/{test,fetch,pages}.yml` | CI, daily data job, manual Pages fallback |

Point format everywhere: `[period, value]` with period `YYYY`, `YYYY-Qn`, `YYYY-MM`, `YYYY-MM-DD` or `YYYY-MM-DDTHH:00` (local Berlin hour), value a float.

---

### Task 1: Package scaffold and HTTP helper

**Files:**
- Create: `fetch/__init__.py` (empty), `fetch/http.py`, `tests/__init__.py` (empty), `tests/test_http.py`, `LICENSE`

**Interfaces:**
- Produces: `fetch.http.get_json(url, headers=None, timeout=60, retries=3, backoff=2.0, opener=urllib.request.urlopen, sleep=time.sleep) -> object`; `fetch.http.FetchError(Exception)`.

- [ ] **Step 1: Write the failing test** — `tests/test_http.py`

```python
import io
import unittest
import urllib.error

from fetch.http import FetchError, get_json


class GetJsonTest(unittest.TestCase):
    def test_returns_parsed_json(self):
        self.assertEqual(get_json("http://x", opener=lambda req, timeout: io.BytesIO(b'{"a": 1}')), {"a": 1})

    def test_retries_then_succeeds(self):
        calls = []

        def opener(req, timeout):
            calls.append(req.full_url)
            if len(calls) < 3:
                raise urllib.error.URLError("down")
            return io.BytesIO(b"[1]")

        self.assertEqual(get_json("http://x", opener=opener, sleep=lambda s: None), [1])
        self.assertEqual(len(calls), 3)

    def test_gives_up_after_retries(self):
        def opener(req, timeout):
            raise urllib.error.URLError("down")

        with self.assertRaises(FetchError):
            get_json("http://x", opener=opener, sleep=lambda s: None)

    def test_bad_json_counts_as_failure(self):
        with self.assertRaises(FetchError):
            get_json("http://x", opener=lambda req, timeout: io.BytesIO(b"<html>"), sleep=lambda s: None)

    def test_sends_extra_headers(self):
        seen = {}

        def opener(req, timeout):
            seen.update(req.headers)
            return io.BytesIO(b"{}")

        get_json("http://x", headers={"x-key": "k"}, opener=opener)
        self.assertEqual(seen["X-key"], "k")  # urllib capitalises header names


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: Run it to see it fail**

Run: `python3 -m unittest tests.test_http -v`
Expected: `ModuleNotFoundError: No module named 'fetch.http'`

- [ ] **Step 3: Implement** — `fetch/http.py`

```python
"""HTTP GET with timeout, retries and backoff. Standard library only."""
import json
import time
import urllib.error
import urllib.request

USER_AGENT = "notstand-fetch/1.0"


class FetchError(Exception):
    """A source could not be fetched after all retries."""


def get_json(url, headers=None, timeout=60, retries=3, backoff=2.0,
             opener=urllib.request.urlopen, sleep=time.sleep):
    last = None
    for attempt in range(retries):
        request = urllib.request.Request(
            url, headers={"User-Agent": USER_AGENT, "Accept": "application/json", **(headers or {})})
        try:
            with opener(request, timeout=timeout) as response:
                return json.load(response)
        except (urllib.error.URLError, TimeoutError, ValueError) as exc:
            last = exc
            if attempt + 1 < retries:
                sleep(backoff * 2 ** attempt)
    raise FetchError(f"{url}: {last}")
```

Create empty `fetch/__init__.py` and `tests/__init__.py`. Create `LICENSE` with the standard MIT text, copyright line `Copyright (c) 2026 nationaler-notstand contributors`.

- [ ] **Step 4: Run tests**

Run: `python3 -m unittest tests.test_http -v`
Expected: 5 tests OK.

- [ ] **Step 5: Commit**

```bash
git add fetch/__init__.py fetch/http.py tests/__init__.py tests/test_http.py LICENSE
git commit -m "feat(fetch): HTTP helper with retries"
```

---

### Task 2: Comparison, alert level and headlines

**Files:**
- Create: `fetch/compare.py`, `tests/test_compare.py`

**Interfaces:**
- Produces (all in `fetch.compare`):
  - `de(value, decimals=1) -> str` German format (`1234.5 -> "1.234,5"`, minus sign U+2212)
  - `signed(value, decimals=1) -> str` (`"+3,0"`, `"−19"`)
  - `fmt_period(period) -> str` (`2017-11 -> 11/2017`, `2021-Q3 -> Q3/2021`, `2026-12-10 -> 10.12.2026`)
  - `year_ago_pair(points) -> (latest, previous) | None`
  - `rolling_pair(points, days=30) -> ([end, mean], [end_year_ago, mean]) | None`
  - `direction(latest, previous, worse) -> "worse" | "better" | "same"` (worse is `"up"` or `"down"`; < 0.5 % relative change is `"same"`)
  - `comparison(points, worse, pair=None) -> {"latest", "previous", "direction"} | None`
  - `alert_level(directions) -> {"level", "name", "worse", "better", "same", "total"}`
  - `headline(points, worse, frequency, decimals=1, suffix="", projection=None, comp=None) -> str | None`

- [ ] **Step 1: Write the failing test** — `tests/test_compare.py`

```python
import unittest
from datetime import date, timedelta

from fetch.compare import (alert_level, comparison, de, direction, fmt_period, headline,
                           rolling_pair, signed, year_ago_pair)


class FormatTest(unittest.TestCase):
    def test_de(self):
        self.assertEqual(de(151286, 0), "151.286")
        self.assertEqual(de(1234.5), "1.234,5")
        self.assertEqual(de(-4.1), "−4,1")
        self.assertEqual(de(-0.01), "0,0")

    def test_signed(self):
        self.assertEqual(signed(3.0), "+3,0")
        self.assertEqual(signed(-18.77, 0), "−19")

    def test_fmt_period(self):
        self.assertEqual(fmt_period("2017-11"), "11/2017")
        self.assertEqual(fmt_period("2021-Q3"), "Q3/2021")
        self.assertEqual(fmt_period("2024"), "2024")
        self.assertEqual(fmt_period("2026-12-10"), "10.12.2026")


class PairTest(unittest.TestCase):
    def test_monthly(self):
        pts = [["2025-10", 92.3], ["2025-11", 91.0], ["2026-10", 90.0]]
        self.assertEqual(year_ago_pair(pts), (["2026-10", 90.0], ["2025-10", 92.3]))

    def test_quarterly_and_yearly(self):
        self.assertEqual(year_ago_pair([["2025-Q2", 1.0], ["2026-Q2", 2.0]])[1], ["2025-Q2", 1.0])
        self.assertEqual(year_ago_pair([["2023", 1.0], ["2024", 2.0]])[1], ["2023", 1.0])

    def test_missing_previous(self):
        self.assertIsNone(year_ago_pair([["2026-09", 1.0], ["2026-10", 2.0]]))
        self.assertIsNone(year_ago_pair([]))

    def test_daily_nearest_within_three_days(self):
        pts = [["2025-12-08", 1.0], ["2025-12-11", 2.0], ["2026-12-10", 3.0]]
        self.assertEqual(year_ago_pair(pts)[1], ["2025-12-11", 2.0])

    def test_rolling_means(self):
        pts, day = [], date(2025, 1, 1)
        while day <= date(2026, 1, 31):
            pts.append([day.isoformat(), 20.0 if day.year == 2026 else 10.0])
            day += timedelta(days=1)
        self.assertEqual(rolling_pair(pts), (["2026-01-31", 20.0], ["2025-01-31", 10.0]))


class DirectionTest(unittest.TestCase):
    def test_direction(self):
        self.assertEqual(direction(90.0, 92.3, "down"), "worse")
        self.assertEqual(direction(4.1, 3.8, "up"), "worse")
        self.assertEqual(direction(63.4, 64.0, "up"), "better")
        self.assertEqual(direction(100.0, 100.4, "up"), "same")

    def test_comparison(self):
        comp = comparison([["2025", 100.0], ["2026", 103.0]], "up")
        self.assertEqual(comp, {"latest": ["2026", 103.0], "previous": ["2025", 100.0], "direction": "worse"})
        self.assertIsNone(comparison([["2026", 1.0]], "up"))

    def test_comparison_uses_given_pair(self):
        comp = comparison([["2026-12-09", 5.0]], "up", (["2026-12-09", 40.0], ["2025-12-09", 50.0]))
        self.assertEqual(comp["direction"], "better")


class LevelTest(unittest.TestCase):
    def test_levels(self):
        self.assertEqual(alert_level(["worse"] * 12 + ["better"] * 3)["level"], 4)
        self.assertEqual(alert_level(["worse"] * 13 + ["better"] * 2)["level"], 5)
        self.assertEqual(alert_level(["worse"] * 3 + ["better"] * 12)["level"], 1)
        level = alert_level(["worse", "better", "same", None])
        self.assertEqual((level["total"], level["worse"], level["better"], level["same"]), (3, 1, 1, 1))
        self.assertEqual(level["level"], 2)
        self.assertEqual(level["name"], "Beobachten")
        self.assertEqual(alert_level([])["level"], 1)


class HeadlineTest(unittest.TestCase):
    def test_drop_from_peak(self):
        pts = [["2017-11", 110.8], ["2020-04", 73.3], ["2025-10", 92.3], ["2026-10", 90.0]]
        self.assertEqual(headline(pts, "down", "monthly"), "−19 % seit dem Hoch 11/2017")

    def test_rise_from_low(self):
        pts = [["2015-Q1", 162.8], ["2021-Q3", 93.3], ["2026-Q2", 183.1]]
        self.assertEqual(headline(pts, "up", "quarterly"), "+96 % seit dem Tief Q3/2021")

    def test_rate_uses_points(self):
        pts = [["2023-02", 3.0], ["2025-10", 3.8], ["2026-10", 4.1]]
        self.assertEqual(headline(pts, "up", "monthly", 1, " %"), "+1,1 Prozentpunkte seit dem Tief 02/2023")

    def test_projection_wins(self):
        self.assertEqual(headline([["2025", 35.9]], "up", "yearly", 1, "", [["2025", 35.9], ["2070", 50.2]]),
                         "Prognose 2070: 50,2")

    def test_record(self):
        pts = [["2010", 100.0], ["2012", 95.0], ["2015", 99.0], ["2020", 98.0], ["2026", 96.0]]
        self.assertEqual(headline(pts, "down", "yearly"), "Niedrigster Wert seit 2012")

    def test_streak(self):
        pts = [["2026-05", 100.0], ["2026-06", 101.0], ["2026-07", 102.0], ["2026-08", 103.0], ["2026-09", 104.0]]
        self.assertEqual(headline(pts, "up", "monthly"), "4 Monate in Folge gestiegen")

    def test_fallback_change(self):
        pts = [["2025", 100.0], ["2026", 103.0]]
        self.assertEqual(headline(pts, "up", "yearly", comp=comparison(pts, "up")), "+3,0 % ggü. Vorjahr")

    def test_daily_uses_year_ago_change_only(self):
        pts = [["2026-12-08", -10.0], ["2026-12-09", 90.0]]
        comp = comparison(pts, "up", (["2026-12-09", 110.0], ["2025-12-09", 100.0]))
        self.assertEqual(headline(pts, "up", "daily", comp=comp), "+10,0 % ggü. Vorjahr")

    def test_empty(self):
        self.assertIsNone(headline([], "up", "yearly"))


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: Run it to see it fail**

Run: `python3 -m unittest tests.test_compare -v`
Expected: `ModuleNotFoundError: No module named 'fetch.compare'`

- [ ] **Step 3: Implement** — `fetch/compare.py`

```python
"""Year-ago comparison, alert level and headlines that are true by construction."""
from datetime import date, timedelta

LEVELS = {1: "Ruhig", 2: "Beobachten", 3: "Angespannt", 4: "Ernst", 5: "Notstand"}
STEP_WORDS = {"monthly": "Monate", "quarterly": "Quartale", "yearly": "Jahre"}
MINUS = "−"


def de(value, decimals=1):
    """German number format: 1234.5 -> '1.234,5'; negatives use a real minus sign."""
    text = f"{abs(value):,.{decimals}f}".replace(",", " ").replace(".", ",").replace(" ", ".")
    return (MINUS if value < 0 and text.strip("0,.") else "") + text


def signed(value, decimals=1):
    return ("+" if value >= 0 else MINUS) + de(abs(value), decimals)


def fmt_period(period):
    if len(period) == 4:
        return period
    if "-Q" in period:
        year, quarter = period.split("-Q")
        return f"Q{quarter}/{year}"
    if len(period) == 7:
        year, month = period.split("-")
        return f"{month}/{year}"
    if len(period) == 10:
        year, month, day = period.split("-")
        return f"{day}.{month}.{year}"
    return period


def _year_back(day):
    try:
        return day.replace(year=day.year - 1)
    except ValueError:  # 29 February
        return day.replace(year=day.year - 1, day=28)


def year_ago_pair(points):
    """(latest, same period one year earlier); daily data: nearest day within ±3 days."""
    if not points:
        return None
    latest = points[-1]
    period = latest[0]
    if len(period) == 10:
        target = _year_back(date.fromisoformat(period))
        best = None
        for other, value in points:
            gap = abs((date.fromisoformat(other) - target).days)
            if gap <= 3 and (best is None or gap < best[0]):
                best = (gap, [other, value])
        return (latest, best[1]) if best else None
    if len(period) == 4:
        wanted = str(int(period) - 1)
    elif "-Q" in period:
        year, quarter = period.split("-Q")
        wanted = f"{int(year) - 1}-Q{quarter}"
    else:
        year, month = period.split("-")
        wanted = f"{int(year) - 1}-{month}"
    for other, value in points:
        if other == wanted:
            return (latest, [other, value])
    return None


def rolling_pair(points, days=30):
    """Mean of the last `days` daily values against the same window one year earlier."""
    if not points:
        return None
    end = date.fromisoformat(points[-1][0])
    prev_end = _year_back(end)

    def mean(last_day):
        first = last_day - timedelta(days=days)
        values = [v for p, v in points if first < date.fromisoformat(p) <= last_day]
        return round(sum(values) / len(values), 2) if len(values) >= days // 2 else None

    now, before = mean(end), mean(prev_end)
    if now is None or before is None:
        return None
    return ([end.isoformat(), now], [prev_end.isoformat(), before])


def direction(latest, previous, worse):
    base = abs(previous) or 1.0
    if abs(latest - previous) / base < 0.005:
        return "same"
    return "worse" if (latest > previous) == (worse == "up") else "better"


def comparison(points, worse, pair=None):
    pair = pair or year_ago_pair(points)
    if not pair:
        return None
    latest, previous = pair
    return {"latest": latest, "previous": previous,
            "direction": direction(latest[1], previous[1], worse)}


def alert_level(directions):
    counted = [d for d in directions if d]
    worse, better, same = (counted.count(k) for k in ("worse", "better", "same"))
    share = worse / len(counted) if counted else 0.0
    level = 1 if share <= 0.2 else 2 if share <= 0.4 else 3 if share <= 0.6 else 4 if share <= 0.8 else 5
    return {"level": level, "name": LEVELS[level], "worse": worse,
            "better": better, "same": same, "total": len(counted)}


def headline(points, worse, frequency, decimals=1, suffix="", projection=None, comp=None):
    """The first statement from a fixed list that the series makes true."""
    if projection:
        period, value = projection[-1]
        return f"Prognose {fmt_period(period)}: {de(value, decimals)}{suffix}"
    if not points:
        return None
    up = worse == "up"
    rate = suffix.strip() == "%"
    latest_period, latest = points[-1]

    if frequency != "daily":
        # 1. Distance from the best value (low when rising is bad, peak when falling is bad).
        best_period, best = (min if up else max)(points, key=lambda p: p[1])
        if best_period != latest_period:
            label = "Tief" if up else "Hoch"
            if rate and abs(latest - best) >= 0.5:
                return f"{signed(latest - best, decimals)} Prozentpunkte seit dem {label} {fmt_period(best_period)}"
            if not rate and best > 0 and abs(latest - best) / best >= 0.10:
                return f"{signed((latest - best) / best * 100, 0)} % seit dem {label} {fmt_period(best_period)}"

        # 2. Worst value for at least five years.
        word = "Höchster" if up else "Niedrigster"
        first_year, latest_year = int(points[0][0][:4]), int(latest_period[:4])
        beaten = [p for p, v in points[:-1] if (v >= latest if up else v <= latest)]
        if not beaten and latest_year - first_year >= 5:
            return f"{word} Wert seit {first_year}"
        if beaten and latest_year - int(beaten[-1][:4]) >= 5:
            return f"{word} Wert seit {beaten[-1][:4]}"

        # 3. Streak of worsening steps at the end.
        streak = 0
        for i in range(len(points) - 1, 0, -1):
            if points[i][1] != points[i - 1][1] and (points[i][1] > points[i - 1][1]) == up:
                streak += 1
            else:
                break
        if streak >= 3 and frequency in STEP_WORDS:
            return f"{streak} {STEP_WORDS[frequency]} in Folge {'gestiegen' if up else 'gefallen'}"

    # 4. Plain change against a year ago.
    if comp:
        new, old = comp["latest"][1], comp["previous"][1]
        if rate:
            return f"{signed(new - old, decimals)} Prozentpunkte ggü. Vorjahr"
        if old:
            return f"{signed((new - old) / abs(old) * 100, 1)} % ggü. Vorjahr"
    return f"Aktuell {de(latest, decimals)}{suffix}"
```

- [ ] **Step 4: Run tests**

Run: `python3 -m unittest tests.test_compare -v`
Expected: all tests OK.

- [ ] **Step 5: Commit**

```bash
git add fetch/compare.py tests/test_compare.py
git commit -m "feat(fetch): year-ago comparison, alert level and headlines"
```

---

### Task 3: Plausibility checks and staleness

**Files:**
- Create: `fetch/validate.py`, `tests/test_validate.py`

**Interfaces:**
- Produces: `fetch.validate.check(points, value_range, previous=None) -> list[str]` (empty = fine); `period_end(period) -> date`; `is_stale(points, stale_after_days, today) -> bool`.
- Age is **not** a rejection reason (old data stays useful); it only sets `stale`.

- [ ] **Step 1: Write the failing test** — `tests/test_validate.py`

```python
import unittest
from datetime import date

from fetch.validate import check, is_stale, period_end


class CheckTest(unittest.TestCase):
    def test_good_data(self):
        self.assertEqual(check([["2025", 1.0], ["2026", 2.0]], (0, 10)), [])

    def test_empty(self):
        self.assertEqual(check([], (0, 10)), ["keine Datenpunkte"])

    def test_order_and_duplicates(self):
        self.assertIn("Perioden nicht aufsteigend oder doppelt", check([["2026", 1.0], ["2025", 2.0]], (0, 10)))
        self.assertIn("Perioden nicht aufsteigend oder doppelt", check([["2025", 1.0], ["2025", 2.0]], (0, 10)))

    def test_not_a_number(self):
        errors = check([["2025", float("nan")], ["2026", "x"]], (0, 10))
        self.assertTrue(any(e.startswith("kein Zahlenwert bei 2025") for e in errors))

    def test_range(self):
        self.assertEqual(check([["2025", 1.0], ["2026", 50.0]], (0, 10)), ["Wert außerhalb 0 bis 10 bei 2026"])

    def test_jump_against_previous_run(self):
        errors = check([["2025", 160.0]], (0, 1000), previous=[["2025", 100.0]])
        self.assertEqual(errors, ["Sprung über 50 % bei 2025: 100.0 → 160.0"])

    def test_small_values_skip_jump_check(self):
        self.assertEqual(check([["2025", 0.9]], (-5, 25), previous=[["2025", 0.5]]), [])


class StaleTest(unittest.TestCase):
    def test_period_end(self):
        self.assertEqual(period_end("2024"), date(2024, 12, 31))
        self.assertEqual(period_end("2026-Q2"), date(2026, 6, 30))
        self.assertEqual(period_end("2026-02"), date(2026, 2, 28))
        self.assertEqual(period_end("2026-12"), date(2026, 12, 31))
        self.assertEqual(period_end("2026-12-10"), date(2026, 12, 10))
        self.assertEqual(period_end("2026-12-10T05:00"), date(2026, 12, 10))

    def test_is_stale(self):
        today = date(2026, 12, 10)
        self.assertFalse(is_stale([["2026-10", 1.0]], 120, today))
        self.assertTrue(is_stale([["2026-06", 1.0]], 120, today))
        self.assertTrue(is_stale([], 120, today))


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: Run it to see it fail**

Run: `python3 -m unittest tests.test_validate -v`
Expected: `ModuleNotFoundError: No module named 'fetch.validate'`

- [ ] **Step 3: Implement** — `fetch/validate.py`

```python
"""Plausibility checks; a topic whose new data fails them keeps its old file."""
import math
from datetime import date, timedelta


def _is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and not math.isnan(value)


def check(points, value_range, previous=None):
    """Return German error messages; an empty list means the data may replace the old file."""
    if not points:
        return ["keine Datenpunkte"]
    errors = []
    periods = [p for p, _ in points]
    if any(a >= b for a, b in zip(periods, periods[1:])):
        errors.append("Perioden nicht aufsteigend oder doppelt")
    bad = [p for p, v in points if not _is_number(v)]
    if bad:
        errors.append(f"kein Zahlenwert bei {bad[0]}")
    low, high = value_range
    outside = [p for p, v in points if _is_number(v) and not low <= v <= high]
    if outside:
        errors.append(f"Wert außerhalb {low} bis {high} bei {outside[0]}")
    if previous:
        old = dict(previous)
        for period, value in points:
            before = old.get(period)
            if (_is_number(value) and before is not None and abs(before) >= 1
                    and abs(value - before) / abs(before) > 0.5):
                errors.append(f"Sprung über 50 % bei {period}: {before} → {value}")
                break
    return errors


def _month_end(year, month):
    first_of_next = date(year + 1, 1, 1) if month == 12 else date(year, month + 1, 1)
    return first_of_next - timedelta(days=1)


def period_end(period):
    if len(period) == 4:
        return date(int(period), 12, 31)
    if "-Q" in period:
        year, quarter = period.split("-Q")
        return _month_end(int(year), int(quarter) * 3)
    if len(period) == 7:
        year, month = period.split("-")
        return _month_end(int(year), int(month))
    return date.fromisoformat(period[:10])


def is_stale(points, stale_after_days, today):
    if not points:
        return True
    return (today - period_end(points[-1][0])).days > stale_after_days
```

- [ ] **Step 4: Run tests**

Run: `python3 -m unittest tests.test_validate -v`
Expected: all tests OK.

- [ ] **Step 5: Commit**

```bash
git add fetch/validate.py tests/test_validate.py
git commit -m "feat(fetch): plausibility checks and staleness"
```

---

### Task 4: Eurostat client

**Files:**
- Create: `fetch/eurostat.py`, `tests/test_eurostat.py`, `tests/fixtures/eurostat_une_rt_m.json`

**Interfaces:**
- Consumes: `fetch.http.get_json`.
- Produces: `fetch.eurostat.url(dataset, filters) -> str`; `parse(js, split_by=None) -> dict`; `fetch(dataset, filters, split_by=None, get=get_json) -> dict`; `series(dataset, filters, get=get_json) -> list[[period, float]]`. `filters` values may be lists (repeated query parameters).

- [ ] **Step 1: Record the fixture**

```bash
mkdir -p tests/fixtures
curl -s 'https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/une_rt_m?geo=DE&s_adj=SA&age=TOTAL&sex=T&unit=PC_ACT&sinceTimePeriod=2025-06' -o tests/fixtures/eurostat_une_rt_m.json
python3 -c "import json; d = json.load(open('tests/fixtures/eurostat_une_rt_m.json')); print(d['id'], d['size'], len(d['value']))"
```
Expected: `['freq', 's_adj', 'age', 'unit', 'sex', 'geo', 'time'] [1, 1, 1, 1, 1, 1, N]` with N ≥ 12 (the dimension order may differ; the parser does not depend on it).

- [ ] **Step 2: Write the failing test** — `tests/test_eurostat.py`

```python
import json
import re
import unittest
from pathlib import Path

from fetch import eurostat

FIXTURES = Path(__file__).parent / "fixtures"

TWO_DIMS = {
    "id": ["geo", "c_birth", "time"],
    "size": [1, 2, 3],
    "dimension": {
        "geo": {"category": {"index": {"DE": 0}}},
        "c_birth": {"category": {"index": {"FOR": 0, "NAT": 1}}},
        "time": {"category": {"index": {"2023": 0, "2024": 1, "2025": 2}}},
    },
    "value": {"0": 30.0, "2": 31.5, "3": 9.0, "4": 9.1, "5": 9.2},
}


class EurostatTest(unittest.TestCase):
    def test_url_repeats_list_filters(self):
        self.assertEqual(
            eurostat.url("edat_lfs_9912", {"geo": "DE", "c_birth": ["A", "B"]}),
            eurostat.BASE + "edat_lfs_9912?geo=DE&c_birth=A&c_birth=B")

    def test_parse_split(self):
        self.assertEqual(eurostat.parse(TWO_DIMS, "c_birth"), {
            "FOR": [["2023", 30.0], ["2025", 31.5]],
            "NAT": [["2023", 9.0], ["2024", 9.1], ["2025", 9.2]],
        })

    def test_parse_list_index_and_values(self):
        js = {"id": ["time"], "size": [2], "dimension": {"time": {"category": {"index": ["2025", "2026"]}}},
              "value": [1.5, None]}
        self.assertEqual(eurostat.parse(js), {None: [["2025", 1.5]]})

    def test_recorded_response(self):
        js = json.loads((FIXTURES / "eurostat_une_rt_m.json").read_text())
        points = eurostat.series("une_rt_m", {}, get=lambda url: js)
        self.assertGreaterEqual(len(points), 12)
        self.assertTrue(all(re.fullmatch(r"\d{4}-\d{2}", p) for p, _ in points))
        self.assertEqual([p for p, _ in points], sorted(p for p, _ in points))
        self.assertTrue(all(1.0 < v < 15.0 for _, v in points))

    def test_fetch_builds_url(self):
        seen = []
        eurostat.fetch("x", {"geo": "DE"}, get=lambda url: seen.append(url) or TWO_DIMS)
        self.assertEqual(seen, [eurostat.BASE + "x?geo=DE"])


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 3: Run it to see it fail**

Run: `python3 -m unittest tests.test_eurostat -v`
Expected: `ImportError: cannot import name 'eurostat'`

- [ ] **Step 4: Implement** — `fetch/eurostat.py`

```python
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
```

- [ ] **Step 5: Run tests**

Run: `python3 -m unittest tests.test_eurostat -v`
Expected: 5 tests OK.

- [ ] **Step 6: Commit**

```bash
git add fetch/eurostat.py tests/test_eurostat.py tests/fixtures/eurostat_une_rt_m.json
git commit -m "feat(fetch): Eurostat JSON-stat client"
```

---

### Task 5: SMARD and Energy-Charts clients

**Files:**
- Create: `fetch/model.py`, `fetch/smard.py`, `fetch/energycharts.py`, `tests/test_smard.py`, `tests/test_energycharts.py`, `tests/fixtures/energycharts_2days.json`

**Interfaces:**
- Produces `fetch.model`:
  ```python
  Fetched(series: list[dict], pair: tuple | None = None, facts: list = [])
  Topic(id, group, title, unit, frequency, worse, source, value_range, stale_after_days, fetch,
        suffix="", decimals=1, label=None, needs=None)
  ```
  A series dict is `{"name": str, "kind": "actual" | "projection" | "stack", "points": [[period, value], …]}`; `series[0]` is always the main `actual` series (validated, compared, sparkline).
- Produces `fetch.smard.daily(filter_id, region="DE", since_year=2019, get=get_json) -> points` (period `YYYY-MM-DD`, Berlin date).
- Produces `fetch.energycharts.strommix(today=None, get=get_json) -> Fetched` with `series[0]` = daily fossil share in % (last 30 full days), then three `stack` series (`Erneuerbar`, `Fossil`, `Sonstige`, hourly GW, last 7 days), `pair` = 30-day fossil share now vs. the same 30 days a year earlier.

- [ ] **Step 1: Record the fixture**

```bash
curl -s 'https://api.energy-charts.info/public_power?country=de&start=2025-11-01&end=2025-11-02' -o tests/fixtures/energycharts_2days.json
python3 -c "import json; d = json.load(open('tests/fixtures/energycharts_2days.json')); print(len(d['unix_seconds']), [p['name'] for p in d['production_types']][:5])"
```
Expected: `192 ['Hydro pumped storage consumption', 'Cross border electricity trading', ...]`

- [ ] **Step 2: Write `fetch/model.py`** (no test of its own; used by the tests below)

```python
"""Data shapes shared by the fetchers, the catalogue and main."""
from dataclasses import dataclass, field
from typing import Callable, Optional


@dataclass
class Fetched:
    series: list                     # [{"name", "kind", "points"}]; series[0] is the main actual series
    pair: Optional[tuple] = None     # (latest, previous) when not derived from series[0]
    facts: list = field(default_factory=list)  # [["Rentenniveau 2025", "48,0 %"], ...]


@dataclass
class Topic:
    id: str
    group: str
    title: str
    unit: str
    frequency: str                   # daily | monthly | quarterly | yearly
    worse: str                       # up | down
    source: dict                     # {"name", "dataset", "url", "license"}
    value_range: tuple
    stale_after_days: int
    fetch: Callable[[], Fetched]
    suffix: str = ""                 # appended to values, e.g. " %"
    decimals: int = 1
    label: Optional[str] = None      # substitute label shown on the card
    needs: Optional[str] = None      # env var that must be set, else the topic is skipped
```

- [ ] **Step 3: Write the failing tests** — `tests/test_smard.py` and `tests/test_energycharts.py`

```python
# tests/test_smard.py
import unittest

from fetch import smard

STAMPS = [1704063600000, 1735686000000, 1767222000000]  # 2024-01-01, 2025-01-01, 2026-01-01 (Berlin)
DAY = 86_400_000


class SmardTest(unittest.TestCase):
    def test_day_of_uses_berlin_time(self):
        self.assertEqual(smard.day_of(1767222000000), "2026-01-01")

    def test_daily_reads_chunks_since_year(self):
        responses = {f"{smard.BASE}/4169/DE/index_day.json": {"timestamps": STAMPS}}
        for ts in STAMPS:
            responses[f"{smard.BASE}/4169/DE/4169_DE_day_{ts}.json"] = {
                "series": [[ts, 50.0], [ts + DAY, None], [ts + 2 * DAY, 60.0]]}
        asked = []

        def get(url):
            asked.append(url)
            return responses[url]

        points = smard.daily(4169, since_year=2025, get=get)
        self.assertEqual(points, [["2025-01-01", 50.0], ["2025-01-03", 60.0],
                                  ["2026-01-01", 50.0], ["2026-01-03", 60.0]])
        self.assertNotIn(f"{smard.BASE}/4169/DE/4169_DE_day_{STAMPS[0]}.json", asked)


if __name__ == "__main__":
    unittest.main()
```

```python
# tests/test_energycharts.py
import json
import unittest
from datetime import date
from pathlib import Path

from fetch import energycharts

FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "energycharts_2days.json").read_text())


class EnergyChartsTest(unittest.TestCase):
    def test_group_values(self):
        rows = energycharts.group_values(FIXTURE)
        self.assertEqual(len(rows), 192)
        self.assertEqual(set(rows[0][1]), {"Erneuerbar", "Fossil", "Sonstige"})
        self.assertTrue(all(v >= 0 for _, r in rows for v in r.values()))

    def test_hourly_means_in_gw(self):
        hours = energycharts.hourly(energycharts.group_values(FIXTURE))
        self.assertEqual(len(hours["Fossil"]), 48)
        self.assertEqual(hours["Fossil"][0][0], "2025-11-01T00:00")
        self.assertTrue(all(0 <= v < 100 for _, v in hours["Erneuerbar"]))

    def test_shares(self):
        rows = energycharts.group_values(FIXTURE)
        share = energycharts.fossil_share(rows)
        self.assertTrue(5 < share < 95)
        daily = energycharts.daily_fossil_share(rows)
        self.assertEqual([d for d, _ in daily], ["2025-11-01", "2025-11-02"])

    def test_strommix(self):
        fetched = energycharts.strommix(today=date(2025, 11, 3), get=lambda url: FIXTURE)
        self.assertEqual(fetched.series[0]["kind"], "actual")
        self.assertEqual([s["name"] for s in fetched.series[1:]], ["Erneuerbar", "Fossil", "Sonstige"])
        self.assertTrue(all(s["kind"] == "stack" for s in fetched.series[1:]))
        latest, previous = fetched.pair
        self.assertEqual((latest[0], previous[0]), ("2025-11-02", "2024-11-02"))


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 4: Run them to see them fail**

Run: `python3 -m unittest tests.test_smard tests.test_energycharts -v`
Expected: `ImportError: cannot import name 'smard'` / `'energycharts'`

- [ ] **Step 5: Implement** — `fetch/smard.py`

```python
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
```

- [ ] **Step 6: Implement** — `fetch/energycharts.py`

```python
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
```

- [ ] **Step 7: Run tests**

Run: `python3 -m unittest tests.test_smard tests.test_energycharts -v`
Expected: all tests OK.

- [ ] **Step 8: Commit**

```bash
git add fetch/model.py fetch/smard.py fetch/energycharts.py tests/test_smard.py tests/test_energycharts.py tests/fixtures/energycharts_2days.json
git commit -m "feat(fetch): SMARD and Energy-Charts clients"
```

---

### Task 6: Manual data, topic catalogue and the runner

**Files:**
- Create: `manual/rente.csv`, `manual/pks.csv`, `fetch/manual.py`, `fetch/topics.py`, `fetch/main.py`, `tests/test_manual.py`, `tests/test_topics.py`, `tests/test_main.py`, `web/data/*.json` (generated)

**Interfaces:**
- Consumes: everything from Tasks 1–5.
- Produces: `fetch.topics.TOPICS` (15 `Topic`s in display order); `fetch.main.run(out_dir: Path, topics, today=None, now=None, env=os.environ) -> dict` (the index); JSON files as documented below for Task 7.

**Topic JSON (`web/data/<id>.json`):** `id, group, title, unit, frequency, worse, suffix, decimals, label, source{name,dataset,url,license}, series[], facts[], comparison{latest,previous,direction}|null, headline, fetched_at, last_ok, stale, error`.

**Index JSON (`web/data/index.json`):** `generated_at, level{level,name,worse,better,same,total}, healthy, topics[{id, group, title, unit, suffix, decimals, label, latest, previous, direction, stale, error, spark}]`, topics ordered by group (`Energie, Wirtschaft, Arbeit, Demografie & Rente, Migration, Sicherheit`), catalogue order inside a group.

- [ ] **Step 1: Write the CSVs**

`manual/rente.csv` and `manual/pks.csv`: content in the appendix at the end of this plan (verified values with a source URL per row). Copy them exactly.

- [ ] **Step 2: Write the failing tests**

```python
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
```

```python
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
```

```python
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


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 3: Run them to see them fail**

Run: `python3 -m unittest tests.test_manual tests.test_topics tests.test_main -v`
Expected: `ImportError` for `fetch.manual`, `fetch.topics`, `fetch.main`.

- [ ] **Step 4: Implement** — `fetch/manual.py`

```python
"""Hand-kept yearly data in manual/*.csv (pension figures, police crime statistics)."""
import csv
from pathlib import Path

from fetch.compare import de
from fetch.model import Fetched

ROOT = Path(__file__).resolve().parent.parent / "manual"


def read(name):
    with open(ROOT / name, newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def column(rows, col):
    return [[row["year"], float(row[col])] for row in rows if row.get(col, "").strip()]


def source_url(name):
    rows = read(name)
    return rows[-1]["source"] if rows else ""


def rente():
    rows = read("rente.csv")
    facts = []
    for col, label in (("rentenniveau_pct", "Rentenniveau"), ("beitragssatz_pct", "Beitragssatz")):
        points = column(rows, col)
        if points:
            facts.append([f"{label} {points[-1][0]}", f"{de(points[-1][1])} %"])
    zuschuss = {"name": "Bundeszuschuss", "kind": "actual", "points": column(rows, "bundeszuschuss_mrd_eur")}
    return Fetched(series=[zuschuss], facts=facts)


def kriminalitaet():
    rows = read("pks.csv")
    facts = []
    total = column(rows, "straftaten_gesamt")
    if total:
        facts.append([f"Straftaten insgesamt {total[-1][0]}", de(total[-1][1], 0)])
    gewalt = {"name": "Gewaltkriminalität", "kind": "actual", "points": column(rows, "gewaltkriminalitaet")}
    return Fetched(series=[gewalt], facts=facts)
```

- [ ] **Step 5: Implement** — `fetch/topics.py`

```python
"""The topic catalogue (step 1: the 15 topics that need no API key)."""
from fetch import energycharts, eurostat, manual, smard
from fetch.compare import rolling_pair
from fetch.model import Fetched, Topic

EUROSTAT_LICENSE = "Eurostat, CC BY 4.0"


def es_source(dataset):
    return {"name": "Eurostat", "dataset": dataset, "license": EUROSTAT_LICENSE,
            "url": f"https://ec.europa.eu/eurostat/databrowser/view/{dataset}/default/table"}


def es(dataset, name="", **filters):
    return lambda: Fetched(series=[{"name": name, "kind": "actual", "points": eurostat.series(dataset, filters)}])


def altenquotient():
    actual = eurostat.series("demo_pjanind", {"geo": "DE", "indic_de": "OLDDEP1", "sinceTimePeriod": "1995"})
    projection = eurostat.series("proj_23ndbi", {"geo": "DE", "indic_de": "OLDDEP1", "projection": "BSL",
                                                 "sinceTimePeriod": actual[-1][0], "untilTimePeriod": "2070"})
    projection = [actual[-1]] + [p for p in projection if p[0] > actual[-1][0]]
    return Fetched(series=[{"name": "Ist", "kind": "actual", "points": actual},
                           {"name": "Projektion", "kind": "projection", "points": projection}])


def bildung_herkunft():
    groups = eurostat.fetch("edat_lfs_9912", {
        "geo": "DE", "isced11": "ED0-2", "age": "Y25-64", "sex": "T", "unit": "PC",
        "c_birth": ["NEU27_2020_FOR", "NAT"], "sinceTimePeriod": "2010"}, split_by="c_birth")
    return Fetched(series=[
        {"name": "Außerhalb der EU geboren", "kind": "actual", "points": groups.get("NEU27_2020_FOR", [])},
        {"name": "In Deutschland geboren", "kind": "actual", "points": groups.get("NAT", [])}])


def strompreis():
    points = smard.daily(4169, since_year=2019)
    return Fetched(series=[{"name": "", "kind": "actual", "points": points}], pair=rolling_pair(points, 30))


SMARD = {"name": "SMARD (Bundesnetzagentur)", "dataset": "Großhandelspreis DE/LU", "license": "CC BY 4.0",
         "url": "https://www.smard.de/home/marktdaten"}
ENERGY_CHARTS = {"name": "Energy-Charts (Fraunhofer ISE)", "dataset": "public_power", "license": "CC BY 4.0",
                 "url": "https://www.energy-charts.info/charts/power/chart.htm?l=de&c=DE"}

TOPICS = [
    Topic("strommix", "Energie", "Strommix: fossiler Anteil",
          "Anteil fossiler Kraftwerke an der Nettostromerzeugung · Grafik: letzte 7 Tage in GW",
          "daily", "up", ENERGY_CHARTS, (0, 100), 7, energycharts.strommix, suffix=" %"),
    Topic("strompreis", "Energie", "Strompreis an der Börse",
          "Day-Ahead-Großhandelspreis, Tagesmittel in €/MWh · Vergleich: 30-Tage-Mittel",
          "daily", "up", SMARD, (-500, 1500), 7, strompreis, suffix=" €/MWh"),
    Topic("inflation", "Wirtschaft", "Inflation", "Harmonisierter Verbraucherpreisindex, Veränderung zum Vorjahresmonat",
          "monthly", "up", es_source("prc_hicp_minr"), (-5, 25), 120,
          es("prc_hicp_minr", geo="DE", coicop18="TOTAL", unit="RCH_A", sinceTimePeriod="2010-01"), suffix=" %"),
    Topic("industrie", "Wirtschaft", "Industrieproduktion", "Verarbeitendes Gewerbe, Index 2021 = 100, saisonbereinigt",
          "monthly", "down", es_source("sts_inpr_m"), (40, 160), 120,
          es("sts_inpr_m", geo="DE", nace_r2="C", s_adj="SCA", unit="I21", indic_bt="PRD", sinceTimePeriod="2010-01")),
    Topic("industriejobs", "Wirtschaft", "Industrie-Beschäftigung", "Verarbeitendes Gewerbe, Beschäftigte, Index 2021 = 100",
          "monthly", "down", es_source("sts_inlb_m"), (60, 140), 120,
          es("sts_inlb_m", geo="DE", nace_r2="C", s_adj="SCA", unit="I21", indic_bt="EMP", sinceTimePeriod="2010-01"),
          label="Ersatzgröße für Entlassungen"),
    Topic("insolvenzen", "Wirtschaft", "Insolvenzen", "Eröffnete Insolvenzverfahren, Index 2021 = 100, saisonbereinigt",
          "quarterly", "up", es_source("sts_rb_q"), (20, 400), 270,
          es("sts_rb_q", geo="DE", indic_bt="BKRT", nace_r2="B-S_X_O_S94", s_adj="SCA", unit="I21",
             sinceTimePeriod="2010-Q1")),
    Topic("schulden", "Wirtschaft", "Staatsschulden", "Bruttoschulden des Staates in % des BIP",
          "quarterly", "up", es_source("gov_10q_ggdebt"), (20, 150), 270,
          es("gov_10q_ggdebt", geo="DE", unit="PC_GDP", sector="S13", na_item="GD", sinceTimePeriod="2010-Q1"),
          suffix=" %"),
    Topic("arbeitslos", "Arbeit", "Arbeitslosenquote", "ILO-Definition, saisonbereinigt, 15–74 Jahre",
          "monthly", "up", es_source("une_rt_m"), (1, 20), 120,
          es("une_rt_m", geo="DE", s_adj="SA", age="TOTAL", sex="T", unit="PC_ACT", sinceTimePeriod="2010-01"),
          suffix=" %"),
    Topic("altenquotient", "Demografie & Rente", "Ü65 je 100 Erwerbsfähige",
          "Personen ab 65 je 100 Personen von 15–64 · gestrichelt: Projektion",
          "yearly", "up", es_source("demo_pjanind"), (10, 80), 900, altenquotient),
    Topic("geburten", "Demografie & Rente", "Kinder pro Frau", "Zusammengefasste Geburtenziffer · Bestandserhalt: 2,1",
          "yearly", "down", es_source("demo_find"), (0.8, 2.5), 900,
          es("demo_find", geo="DE", indic_de="TOTFERRT", sinceTimePeriod="1995"), decimals=2),
    Topic("rente", "Demografie & Rente", "Bundeszuschuss zur Rente",
          "Bundeszuschüsse an die allgemeine Rentenversicherung, Mrd. €, nominal (Rechnungsergebnisse)",
          "yearly", "up", {"name": "Deutsche Rentenversicherung / BMAS", "dataset": "manual/rente.csv",
                           "license": "amtliche Veröffentlichung", "url": manual.source_url("rente.csv")},
          (30, 250), 900, manual.rente, suffix=" Mrd. €"),
    Topic("auswanderung", "Migration", "Auswanderung Deutscher", "Fortzüge deutscher Staatsangehöriger pro Jahr",
          "yearly", "up", es_source("migr_emi1ctz"), (20_000, 500_000), 900,
          es("migr_emi1ctz", geo="DE", citizen="NAT", age="TOTAL", sex="T", agedef="COMPLET", unit="NR",
             sinceTimePeriod="2008"), decimals=0),
    Topic("bildung_herkunft", "Migration", "Geringe Qualifikation nach Geburtsland",
          "25–64-Jährige ohne Berufsabschluss oder Abitur (ISCED 0–2), in %",
          "yearly", "up", es_source("edat_lfs_9912"), (1, 90), 900, bildung_herkunft,
          suffix=" %", label="Bestand, keine Zuzüge"),
    Topic("toetungen", "Sicherheit", "Vorsätzliche Tötungsdelikte", "Polizeilich erfasste Fälle je 100.000 Einwohner",
          "yearly", "up", es_source("crim_off_cat"), (0.1, 5), 900,
          es("crim_off_cat", geo="DE", iccs="ICCS0101", unit="P_HTHAB", sinceTimePeriod="2008"), decimals=2),
    Topic("kriminalitaet", "Sicherheit", "Gewaltkriminalität", "Polizeilich erfasste Fälle pro Jahr (PKS)",
          "yearly", "up", {"name": "BKA, Polizeiliche Kriminalstatistik", "dataset": "manual/pks.csv",
                           "license": "amtliche Veröffentlichung", "url": manual.source_url("pks.csv")},
          (50_000, 500_000), 900, manual.kriminalitaet, decimals=0),
]
```

- [ ] **Step 6: Implement** — `fetch/main.py`

```python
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
```

- [ ] **Step 7: Run all unit tests**

Run: `python3 -m unittest discover -s tests -t . -v`
Expected: all tests OK.

- [ ] **Step 8: First real run (network)**

Run: `python3 -m fetch.main --out web/data`
Expected: one line per topic, every topic `ok` (a `STALE` marker is acceptable only for yearly topics), last line `Notstandsstufe N (…)`. If a topic errors, fix the query or range in `fetch/topics.py` (re-check the filter against the Eurostat API) and rerun; do not widen a value range to hide a real problem.

Then check: `ls web/data | wc -l` → 16 files; `python3 -c "import json; i=json.load(open('web/data/index.json')); print(i['level'], i['healthy'])"`.

- [ ] **Step 9: Commit**

```bash
git add manual fetch/manual.py fetch/topics.py fetch/main.py tests/test_manual.py tests/test_topics.py tests/test_main.py web/data
git commit -m "feat(fetch): topic catalogue, runner and first data"
```

---

### Task 7: The page

**Files:**
- Create: `web/index.html`, `web/style.css`, `web/charts.js`, `web/app.js`, `web/impressum.html`, `web/fonts/*.woff2`, `web/fonts/LICENSE-*.txt`, `tests/page_check.mjs`

**Interfaces:**
- Consumes: `web/data/index.json` and `web/data/<id>.json` (Task 6 shapes).
- Produces (`web/charts.js`): `fmtNum(v, decimals)`, `fmtPeriod(period)`, `toTime(period)`, `lineChart(fig, series, {decimals, suffix})`, `stackChart(fig, stacks, {decimals, suffix})`, `sparkline(points) -> svg string`.

- [ ] **Step 1: Fonts (pinned @fontsource 5.3.0, July 2026)**

```bash
mkdir -p web/fonts
for f in space-grotesk@5.3.0/files/space-grotesk-latin-500-normal space-grotesk@5.3.0/files/space-grotesk-latin-700-normal ibm-plex-mono@5.3.0/files/ibm-plex-mono-latin-400-normal ibm-plex-mono@5.3.0/files/ibm-plex-mono-latin-600-normal; do
  curl -sf "https://cdn.jsdelivr.net/npm/@fontsource/$f.woff2" -o "web/fonts/$(basename $f).woff2"
done
curl -sf https://cdn.jsdelivr.net/npm/@fontsource/space-grotesk@5.3.0/LICENSE -o web/fonts/LICENSE-space-grotesk.txt
curl -sf https://cdn.jsdelivr.net/npm/@fontsource/ibm-plex-mono@5.3.0/LICENSE -o web/fonts/LICENSE-ibm-plex-mono.txt
ls -l web/fonts
```
Expected: four `.woff2` files of 10–30 KB and two licence files (SIL Open Font License).

- [ ] **Step 2: Write the page check first** — `tests/page_check.mjs`

```js
// Opens web/ in headless Chromium at desktop and phone width. Fails on console errors,
// failed requests, sideways overflow or a dead tooltip. Screenshots go to artifacts/.
import { createServer } from 'node:http';
import { mkdir, readFile } from 'node:fs/promises';
import { extname, join, normalize, resolve } from 'node:path';
import { chromium } from 'playwright-core';

const ROOT = resolve('web');
const TYPES = {
  '.html': 'text/html; charset=utf-8', '.js': 'text/javascript', '.css': 'text/css',
  '.json': 'application/json', '.woff2': 'font/woff2', '.svg': 'image/svg+xml',
};
const server = createServer(async (req, res) => {
  const path = normalize(decodeURIComponent(new URL(req.url, 'http://x').pathname));
  const file = join(ROOT, path.endsWith('/') ? `${path}index.html` : path);
  if (!file.startsWith(ROOT)) return res.writeHead(403).end();
  try {
    res.writeHead(200, { 'content-type': TYPES[extname(file)] ?? 'application/octet-stream' }).end(await readFile(file));
  } catch {
    res.writeHead(404).end('not found');
  }
});
await new Promise((ok) => server.listen(0, '127.0.0.1', ok));
const base = `http://127.0.0.1:${server.address().port}/`;
await mkdir('artifacts', { recursive: true });
const browser = await chromium.launch(process.env.CHROMIUM_PATH ? { executablePath: process.env.CHROMIUM_PATH } : {});
const failures = [];
for (const [name, width, height] of [['desktop', 1280, 900], ['phone', 390, 844]]) {
  const page = await browser.newPage({ viewport: { width, height }, deviceScaleFactor: 2 });
  page.on('console', (msg) => msg.type() === 'error' && failures.push(`${name}: console: ${msg.text()}`));
  page.on('pageerror', (err) => failures.push(`${name}: ${err.message}`));
  page.on('requestfailed', (req) => failures.push(`${name}: request failed ${req.url()}`));
  page.on('response', (res) => res.status() >= 400 && failures.push(`${name}: HTTP ${res.status()} ${res.url()}`));
  await page.goto(base, { waitUntil: 'networkidle' });
  await page.waitForFunction(() => document.getElementById('level').textContent.trim() !== '–', null, { timeout: 15000 });
  await page.waitForFunction(
    () => [...document.querySelectorAll('.card')].every((c) => c.querySelector('.fig svg, .na')), null, { timeout: 15000 });
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  if (overflow > 1) failures.push(`${name}: page is ${overflow}px wider than the screen`);
  const svg = await page.$('.fig svg');
  if (svg) {
    await svg.scrollIntoViewIfNeeded();
    const box = await svg.boundingBox();
    await page.mouse.move(box.x + box.width * 0.6, box.y + box.height / 2);
    if (await page.$eval('.fig .tip', (t) => t.hidden)) failures.push(`${name}: tooltip did not open on hover`);
    await page.mouse.move(0, 0);
  }
  await page.screenshot({ path: `artifacts/${name}.png`, fullPage: true });
  await page.close();
}
await browser.close();
server.close();
if (failures.length) {
  console.error(failures.join('\n'));
  process.exit(1);
}
console.log('page check passed: desktop + phone');
```

Local run setup (once, outside the repo, in the job's tmp dir):
```bash
TOOLS=$CLAUDE_JOB_DIR/tmp/pw && mkdir -p $TOOLS && (cd $TOOLS && npm install --no-save --no-package-lock playwright-core@1.65.1)
export NODE_PATH=$TOOLS/node_modules
export CHROMIUM_PATH=$(ls -d ~/.cache/ms-playwright/chromium_headless_shell-*/chrome-headless-shell-linux64/chrome-headless-shell | tail -1)
```
Node resolves ESM imports without `NODE_PATH`, so symlink instead: `ln -sfn $TOOLS/node_modules node_modules` in the repo root (it is gitignored in this task, Step 8).

Run: `node tests/page_check.mjs`
Expected: FAIL (`HTTP 404 …/index.html` or `#level` missing) — the page does not exist yet.

- [ ] **Step 3: Write `web/index.html`**

```html
<!doctype html>
<html lang="de">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Lagebild Deutschland – Nationaler Notstand</title>
<meta name="description" content="Deutschland in Zahlen: Energie, Wirtschaft, Arbeit, Demografie, Migration und Sicherheit. Echte Daten aus amtlichen Quellen, täglich aktualisiert.">
<link rel="icon" href="data:,">
<link rel="preload" href="fonts/space-grotesk-latin-700-normal.woff2" as="font" type="font/woff2" crossorigin>
<link rel="stylesheet" href="style.css">
<script type="module" src="app.js"></script>
</head>
<body>
<header class="bar">
  <span class="bar-title">Lagebild Deutschland</span>
  <span id="stand" class="bar-stand">Stand wird geladen …</span>
</header>
<main class="wrap">
  <section class="hero" aria-labelledby="level-title">
    <div class="hero-main">
      <p class="eyebrow" id="level-title">Notstandsstufe</p>
      <p class="level"><span id="level">–</span> / 5</p>
      <h1 id="level-text" class="level-text">Daten werden geladen …</h1>
    </div>
    <div class="hero-scale">
      <ol id="scale" class="scale" aria-label="Stufen 1 bis 5">
        <li>1 Ruhig</li><li>2 Beobachten</li><li>3 Angespannt</li><li>4 Ernst</li><li>5 Notstand</li>
      </ol>
      <p class="rule">Regel: Anteil der Themen, die schlechter sind als vor einem Jahr. Bis 20 % ist Stufe 1, über 80 % Stufe 5. Verbesserungen zählen mit.</p>
    </div>
  </section>
  <section aria-labelledby="list-title">
    <h2 id="list-title">Alle Themen</h2>
    <div class="scroll">
      <table id="list" class="list">
        <thead><tr><th scope="col">Thema</th><th scope="col">Verlauf</th><th scope="col" class="num">Vor 1 Jahr</th><th scope="col" class="num">Aktuell</th><th scope="col">Trend</th></tr></thead>
        <tbody></tbody>
      </table>
    </div>
  </section>
  <div id="groups"></div>
</main>
<footer class="wrap foot">
  <p><strong>Alle Zahlen echt.</strong> Jede Grafik nennt ihre Quelle und das Abrufdatum. Überschriften werden aus den Daten berechnet.</p>
  <p>Quellen: Eurostat (CC BY 4.0) · SMARD/Bundesnetzagentur (CC BY 4.0) · Energy-Charts/Fraunhofer ISE (CC BY 4.0) · Deutsche Rentenversicherung · BKA.</p>
  <p id="health"></p>
  <p><a href="https://github.com/HeosSacer/nationaler-notstand">Quellcode auf GitHub</a> · <a href="impressum.html">Impressum</a></p>
</footer>
</body>
</html>
```

- [ ] **Step 4: Write `web/style.css`**

```css
@font-face{font-family:"Space Grotesk";src:url(fonts/space-grotesk-latin-500-normal.woff2) format("woff2");font-weight:500;font-display:swap}
@font-face{font-family:"Space Grotesk";src:url(fonts/space-grotesk-latin-700-normal.woff2) format("woff2");font-weight:700;font-display:swap}
@font-face{font-family:"IBM Plex Mono";src:url(fonts/ibm-plex-mono-latin-400-normal.woff2) format("woff2");font-weight:400;font-display:swap}
@font-face{font-family:"IBM Plex Mono";src:url(fonts/ibm-plex-mono-latin-600-normal.woff2) format("woff2");font-weight:600;font-display:swap}
:root{color-scheme:dark;--bg:#15171a;--panel:#1b1e22;--ink:#ecebe6;--mut:#a3a9b0;--line:#33373d;--amber:#ffb000;--s1:#00a888;--s2:#e76624;--s3:#338ced;--mono:"IBM Plex Mono",ui-monospace,monospace}
*{box-sizing:border-box;min-width:0}
body{margin:0;background:var(--bg);color:var(--ink);font:500 16px/1.55 "Space Grotesk",system-ui,sans-serif}
a{color:var(--amber)}a:hover{color:#ffd166}
:focus-visible{outline:2px solid var(--amber);outline-offset:2px}
.wrap{max-width:1200px;margin:0 auto;padding:0 max(4vw,16px)}
.bar{display:flex;flex-wrap:wrap;justify-content:space-between;gap:4px 16px;padding:12px max(4vw,16px);border-bottom:1px solid var(--line);font:13px/1.4 var(--mono)}
.bar-title{color:var(--amber);font-weight:600;letter-spacing:.08em;text-transform:uppercase}
.bar-stand{color:var(--mut)}
.hero{margin:32px 0 8px;border:2px solid var(--amber);border-radius:8px;padding:clamp(20px,4vw,32px);display:flex;flex-wrap:wrap;gap:24px 32px;align-items:center}
.hero-main{flex:1 1 320px}.hero-scale{flex:1 1 360px}
.eyebrow{margin:0;font:600 14px/1.3 var(--mono);color:var(--amber);letter-spacing:.1em;text-transform:uppercase}
.level{margin:4px 0 8px;font-size:clamp(72px,14vw,120px);line-height:1;font-weight:700}
.level-text{margin:0;font-size:20px;line-height:1.4;font-weight:500;text-wrap:balance}
.scale{list-style:none;margin:0 0 10px;padding:0;display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:6px;font:12px/1.3 var(--mono);color:var(--mut)}
.scale li{position:relative;padding-top:54px}
.scale li::before{content:"";position:absolute;inset:0 0 auto;height:46px;border-radius:4px;background:#2a2d32}
.scale li.past::before{background:#6b5216}
.scale li.on{color:var(--amber);font-weight:600}
.scale li.on::before{background:var(--amber)}
.rule{margin:0;font-size:13px;color:var(--mut)}
h2{font-size:22px;line-height:1.2;margin:40px 0 12px}
.scroll{overflow-x:auto}
.list{width:100%;min-width:720px;border-collapse:collapse}
.list th{font:400 12px/1.4 var(--mono);color:var(--mut);text-align:left;padding:8px 16px 8px 0;border-bottom:1px solid var(--line)}
.list td{padding:12px 16px 12px 0;border-bottom:1px solid var(--line);vertical-align:middle}
.list .grp td{padding-top:22px;font:600 13px/1.4 var(--mono);color:var(--amber);border-bottom:0}
.list a{color:var(--ink);text-decoration:none}.list a:hover{color:var(--amber)}
.sub{display:block;font-size:12px;color:var(--mut);font-family:"Space Grotesk",system-ui,sans-serif}
.list .num,.list th.num{text-align:right;white-space:nowrap}
.num{font-family:var(--mono)}
.cur{font-size:18px;font-weight:600}
.dir{white-space:nowrap;font-size:14px}.dir.worse{color:var(--amber)}.dir.better,.dir.same{color:var(--mut)}
.dir svg{width:14px;height:14px;vertical-align:-2px;margin-right:4px}
.spark{width:160px;height:36px;display:block}
.spark path{fill:none;stroke:var(--ink);stroke-width:1.5;stroke-linejoin:round}.spark circle{fill:var(--amber)}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(460px,100%),1fr));gap:16px}
.card{background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:20px;display:flex;flex-direction:column;gap:10px;scroll-margin-top:16px}
.card h3{margin:0;font-size:15px;font-weight:500;color:var(--mut)}
.headline{margin:0;font-size:24px;line-height:1.2;font-weight:700;text-wrap:balance}
.unit{margin:0;font-size:13px;color:var(--mut)}
.badges{display:flex;flex-wrap:wrap;gap:6px}
.badge{font:12px/1 var(--mono);padding:6px 8px;border-radius:999px;background:#2a2d32}
.badge.warn{background:#3d2f0f;color:var(--amber)}
.facts{display:flex;flex-wrap:wrap;gap:4px 20px;margin:0;font-size:14px}.facts b{font-family:var(--mono)}
.legend{display:flex;flex-wrap:wrap;gap:4px 16px;font-size:13px;color:var(--mut)}
.legend i{display:inline-block;width:12px;height:12px;border-radius:3px;margin-right:6px;vertical-align:-1px}
.fig{position:relative;height:240px}
.fig>svg{position:absolute;inset:0;width:100%;height:100%;touch-action:pan-y}
.fig .g{stroke:var(--line);stroke-width:1}
.fig text{font:11px var(--mono);fill:var(--mut)}
.fig .yl{text-anchor:end}.fig .xl{text-anchor:middle}
.fig .l0,.fig .c1,.fig .c2,.fig .pj{fill:none;stroke-width:2;stroke-linejoin:round;stroke-linecap:round}
.fig .l0{stroke:var(--ink)}.fig .c1{stroke:var(--s3)}.fig .c2{stroke:var(--s2)}
.fig .pj{stroke:var(--mut);stroke-dasharray:5 5}
.fig .dot{fill:var(--amber);stroke:var(--panel);stroke-width:2}
.fig .el{fill:var(--ink);font-weight:600;font-size:12px}
.fig .cross{stroke:var(--mut);stroke-width:1}
.fig .a1{fill:var(--s1)}.fig .a2{fill:var(--s2)}.fig .a3{fill:var(--s3)}
.fig .ae{fill:none;stroke:var(--panel);stroke-width:2}
.tip{position:absolute;top:4px;left:0;pointer-events:none;background:#0f1113;border:1px solid var(--line);border-radius:6px;padding:6px 8px;font:12px/1.5 var(--mono);display:flex;flex-direction:column;white-space:nowrap;z-index:1}
.tip[hidden]{display:none}
.na{min-height:160px;display:grid;place-content:center;gap:6px;text-align:center;color:var(--mut);border:1px dashed var(--line);border-radius:6px;padding:16px}
details{font-size:13px}
summary{cursor:pointer;color:var(--mut);min-height:44px;display:flex;align-items:center}
details table{border-collapse:collapse;width:100%}
details th,details td{padding:4px 8px 4px 0;border-bottom:1px solid var(--line);text-align:left;font-weight:400}
details td+td,details th+th{text-align:right;font-family:var(--mono)}
.src{margin:0;font-size:12px;color:var(--mut)}
.foot{padding-top:32px;padding-bottom:48px;font-size:13px;color:var(--mut);display:flex;flex-direction:column;gap:6px}
.foot p{margin:0}
@media (max-width:600px){.headline{font-size:20px}.fig{height:200px}.card{padding:16px}}
```

- [ ] **Step 5: Write `web/charts.js`**

```js
// Hand-written SVG charts. Every chart is drawn at its real pixel size and redrawn on resize.
const NS = 'http://www.w3.org/2000/svg';
const DAY = 864e5;
const formats = new Map();

export function fmtNum(value, decimals = 1) {
  if (!formats.has(decimals)) {
    formats.set(decimals, new Intl.NumberFormat('de-DE', { minimumFractionDigits: decimals, maximumFractionDigits: decimals }));
  }
  return formats.get(decimals).format(value).replace('-', '−');
}

export function fmtPeriod(p) {
  let m;
  if (/^\d{4}$/.test(p)) return p;
  if ((m = p.match(/^(\d{4})-Q(\d)$/))) return `Q${m[2]}/${m[1]}`;
  if ((m = p.match(/^(\d{4})-(\d{2})$/))) return `${m[2]}/${m[1]}`;
  if ((m = p.match(/^(\d{4})-(\d{2})-(\d{2})T(\d{2}):00$/))) return `${m[3]}.${m[2]}. ${m[4]}:00`;
  if ((m = p.match(/^(\d{4})-(\d{2})-(\d{2})$/))) return `${m[3]}.${m[2]}.${m[1]}`;
  return p;
}

export function toTime(p) {
  let m;
  if ((m = p.match(/^(\d{4})$/))) return Date.UTC(+m[1], 0, 1);
  if ((m = p.match(/^(\d{4})-Q(\d)$/))) return Date.UTC(+m[1], (+m[2] - 1) * 3, 1);
  if ((m = p.match(/^(\d{4})-(\d{2})$/))) return Date.UTC(+m[1], +m[2] - 1, 1);
  if ((m = p.match(/^(\d{4})-(\d{2})-(\d{2})(?:T(\d{2}):00)?$/))) return Date.UTC(+m[1], +m[2] - 1, +m[3], +(m[4] ?? 0));
  return NaN;
}

function niceTicks(lo, hi, count) {
  const span = hi - lo || 1;
  const mag = 10 ** Math.floor(Math.log10(span / count));
  const step = [1, 2, 2.5, 5, 10].map((f) => f * mag).find((s) => span / s <= count) ?? 10 * mag;
  const ticks = [];
  for (let v = Math.ceil(lo / step) * step; v <= hi + step * 1e-9; v += step) ticks.push(Number(v.toFixed(10)));
  return { ticks, decimals: step >= 1 ? 0 : step >= 0.1 ? 1 : 2 };
}

function timeTicks(t0, t1, max) {
  const out = [];
  const pad = (n) => String(n).padStart(2, '0');
  if (t1 - t0 <= 20 * DAY) {
    const step = Math.max(1, Math.ceil((t1 - t0) / DAY / max)) * DAY;
    for (let t = Math.ceil(t0 / DAY) * DAY; t <= t1; t += step) {
      const d = new Date(t);
      out.push([t, `${pad(d.getUTCDate())}.${pad(d.getUTCMonth() + 1)}.`]);
    }
    return out;
  }
  const y0 = new Date(t0).getUTCFullYear();
  const y1 = new Date(t1).getUTCFullYear();
  if (y1 - y0 < 2) {
    for (let y = y0; y <= y1; y++) {
      for (const mo of [0, 6]) {
        const t = Date.UTC(y, mo, 1);
        if (t >= t0 && t <= t1) out.push([t, `${pad(mo + 1)}/${y}`]);
      }
    }
    return out;
  }
  const step = [1, 2, 5, 10, 20, 25].find((s) => (y1 - y0) / s <= max) ?? 50;
  for (let y = Math.ceil(y0 / step) * step; y <= y1; y += step) {
    const t = Date.UTC(y, 0, 1);
    if (t >= t0) out.push([t, String(y)]);
  }
  return out;
}

function frame(fig, label) {
  const svg = document.createElementNS(NS, 'svg');
  svg.setAttribute('role', 'img');
  svg.setAttribute('aria-label', label);
  const tip = document.createElement('div');
  tip.className = 'tip';
  tip.hidden = true;
  fig.append(svg, tip);
  return { svg, tip };
}

function showTip(tip, svg, cross, x, W, heading, lines) {
  cross.setAttribute('x1', x);
  cross.setAttribute('x2', x);
  cross.setAttribute('visibility', 'visible');
  const strong = document.createElement('strong');
  strong.textContent = heading;
  tip.replaceChildren(strong, ...lines.map((text) => Object.assign(document.createElement('span'), { textContent: text })));
  tip.hidden = false;
  tip.style.left = `${Math.max(0, Math.min(x + 12, W - tip.offsetWidth - 4))}px`;
}

function hideTip(tip, cross) {
  tip.hidden = true;
  cross?.setAttribute('visibility', 'hidden');
}

export function lineChart(fig, series, { decimals = 1, suffix = '' } = {}) {
  const lines = series.filter((s) => s.points.length)
    .map((s) => ({ ...s, pts: s.points.map(([p, v]) => [toTime(p), v, p]) }));
  const actual = lines.filter((s) => s.kind === 'actual');
  const multi = actual.length > 1;
  const all = lines.flatMap((s) => s.pts);
  const t0 = Math.min(...all.map((p) => p[0]));
  const t1 = Math.max(...all.map((p) => p[0]));
  const vmin = Math.min(...all.map((p) => p[1]));
  const vmax = Math.max(...all.map((p) => p[1]));
  const pad = (vmax - vmin) * 0.08 || Math.abs(vmax) * 0.1 || 1;
  const lo = vmin - pad;
  const hi = vmax + pad;
  const main = (actual[0] ?? lines[0]).pts;
  const { svg, tip } = frame(fig, `Verlauf von ${fmtPeriod(main[0][2])} bis ${fmtPeriod(main.at(-1)[2])}, zuletzt ${fmtNum(main.at(-1)[1], decimals)}${suffix}`);
  let geo = null;

  const endText = lines.map((ln) => fmtNum(ln.pts.at(-1)[1], decimals));

  const draw = () => {
    const W = fig.clientWidth;
    const H = fig.clientHeight;
    if (!W || !H) return;
    const narrow = W < 520;
    const { ticks, decimals: td } = niceTicks(lo, hi, narrow ? 3 : 4);
    const tickText = ticks.map((v) => fmtNum(v, td));
    // Margins sized to the longest label (mono font: ~6.8 px per char at 11 px, ~7.4 at 12 px).
    const m = {
      l: 10 + 6.8 * Math.max(...tickText.map((t) => t.length)),
      r: 14 + 7.4 * Math.max(...endText.map((t) => t.length)),
      t: 12,
      b: 24,
    };
    const X = (t) => m.l + ((t - t0) / (t1 - t0 || 1)) * (W - m.l - m.r);
    const Y = (v) => m.t + (1 - (v - lo) / (hi - lo)) * (H - m.t - m.b);
    let s = '';
    ticks.forEach((v, i) => {
      const y = Y(v).toFixed(1);
      s += `<line class="g" x1="${m.l}" x2="${W - m.r}" y1="${y}" y2="${y}"/><text class="yl" x="${m.l - 6}" y="${(+y + 4).toFixed(1)}">${tickText[i]}</text>`;
    });
    for (const [t, label] of timeTicks(t0, t1, narrow ? 3 : 6)) {
      s += `<text class="xl" x="${X(t).toFixed(1)}" y="${H - 6}">${label}</text>`;
    }
    for (const ln of lines) {
      const cls = ln.kind === 'projection' ? 'pj' : multi ? `c${actual.indexOf(ln) + 1}` : 'l0';
      s += `<path class="${cls}" d="M${ln.pts.map((p) => `${X(p[0]).toFixed(1)},${Y(p[1]).toFixed(1)}`).join('L')}"/>`;
    }
    const ends = lines.map((ln, i) => ({ x: X(ln.pts.at(-1)[0]), y: Y(ln.pts.at(-1)[1]), text: endText[i] }))
      .sort((a, b) => a.y - b.y);
    let prev = -Infinity;
    for (const e of ends) {
      const ly = Math.max(e.y, prev + 14);
      prev = ly;
      s += `<circle class="dot" cx="${e.x.toFixed(1)}" cy="${e.y.toFixed(1)}" r="4"/><text class="el" x="${(e.x + 8).toFixed(1)}" y="${(ly + 4).toFixed(1)}">${e.text}</text>`;
    }
    s += `<line class="cross" x1="0" x2="0" y1="${m.t}" y2="${H - m.b}" visibility="hidden"/>`;
    svg.setAttribute('viewBox', `0 0 ${W} ${H}`);
    svg.innerHTML = s;
    geo = { X, W, cross: svg.querySelector('.cross') };
  };

  const move = (ev) => {
    if (!geo) return;
    const x = ev.clientX - svg.getBoundingClientRect().left;
    let best = null;
    for (const ln of lines) {
      for (const p of ln.pts) {
        const d = Math.abs(geo.X(p[0]) - x);
        if (!best || d < best.d) best = { d, t: p[0], period: p[2] };
      }
    }
    const rows = lines.map((ln) => [ln, ln.pts.find((p) => p[0] === best.t)]).filter(([, p]) => p)
      .map(([ln, p]) => `${lines.length > 1 ? `${ln.name}: ` : ''}${fmtNum(p[1], decimals)}${suffix}`);
    showTip(tip, svg, geo.cross, geo.X(best.t), geo.W, fmtPeriod(best.period), rows);
  };
  svg.addEventListener('pointermove', move);
  svg.addEventListener('pointerdown', move);
  svg.addEventListener('pointerleave', () => hideTip(tip, geo?.cross));
  new ResizeObserver(draw).observe(fig);
  draw();
}

export function stackChart(fig, stacks, { decimals = 1, suffix = '' } = {}) {
  const times = stacks[0].points.map(([p]) => [toTime(p), p]);
  const layers = [];
  let base = times.map(() => 0);
  for (const s of stacks) {
    const top = s.points.map(([, v], i) => base[i] + v);
    layers.push({ name: s.name, base, top, vals: s.points.map(([, v]) => v) });
    base = top;
  }
  const t0 = times[0][0];
  const t1 = times.at(-1)[0];
  const hi = Math.max(...base) * 1.05 || 1;
  const { svg, tip } = frame(fig, `Stromerzeugung nach Quelle von ${fmtPeriod(times[0][1])} bis ${fmtPeriod(times.at(-1)[1])}`);
  let geo = null;

  const draw = () => {
    const W = fig.clientWidth;
    const H = fig.clientHeight;
    if (!W || !H) return;
    const narrow = W < 520;
    const m = { l: 40, r: 16, t: 12, b: 24 };
    const X = (t) => m.l + ((t - t0) / (t1 - t0 || 1)) * (W - m.l - m.r);
    const Y = (v) => m.t + (1 - v / hi) * (H - m.t - m.b);
    const { ticks, decimals: td } = niceTicks(0, hi, narrow ? 3 : 4);
    let s = '';
    for (const v of ticks) {
      const y = Y(v).toFixed(1);
      s += `<line class="g" x1="${m.l}" x2="${W - m.r}" y1="${y}" y2="${y}"/><text class="yl" x="${m.l - 6}" y="${(+y + 4).toFixed(1)}">${fmtNum(v, td)}</text>`;
    }
    for (const [t, label] of timeTicks(t0, t1, narrow ? 4 : 7)) {
      s += `<text class="xl" x="${X(t).toFixed(1)}" y="${H - 6}">${label}</text>`;
    }
    layers.forEach((layer, k) => {
      const upper = times.map(([t], i) => `${X(t).toFixed(1)},${Y(layer.top[i]).toFixed(1)}`);
      const lower = times.map(([t], i) => `${X(t).toFixed(1)},${Y(layer.base[i]).toFixed(1)}`).reverse();
      s += `<path class="a${k + 1}" d="M${upper.join('L')}L${lower.join('L')}Z"/><path class="ae" d="M${upper.join('L')}"/>`;
    });
    s += `<line class="cross" x1="0" x2="0" y1="${m.t}" y2="${H - m.b}" visibility="hidden"/>`;
    svg.setAttribute('viewBox', `0 0 ${W} ${H}`);
    svg.innerHTML = s;
    geo = { X, W, cross: svg.querySelector('.cross') };
  };

  const move = (ev) => {
    if (!geo) return;
    const x = ev.clientX - svg.getBoundingClientRect().left;
    let i = 0;
    times.forEach(([t], k) => { if (Math.abs(geo.X(t) - x) < Math.abs(geo.X(times[i][0]) - x)) i = k; });
    const total = layers.reduce((sum, l) => sum + l.vals[i], 0);
    const fossil = layers.find((l) => l.name === 'Fossil');
    const rows = layers.map((l) => `${l.name}: ${fmtNum(l.vals[i], decimals)}${suffix}`);
    if (fossil && total) rows.push(`Fossiler Anteil: ${fmtNum((100 * fossil.vals[i]) / total, 1)} %`);
    showTip(tip, svg, geo.cross, geo.X(times[i][0]), geo.W, fmtPeriod(times[i][1]), rows);
  };
  svg.addEventListener('pointermove', move);
  svg.addEventListener('pointerdown', move);
  svg.addEventListener('pointerleave', () => hideTip(tip, geo?.cross));
  new ResizeObserver(draw).observe(fig);
  draw();
}

export function sparkline(points) {
  const W = 160;
  const H = 36;
  const ts = points.map(([p]) => toTime(p));
  const vs = points.map(([, v]) => v);
  const lo = Math.min(...vs);
  const hi = Math.max(...vs);
  const X = (t) => 3 + ((t - ts[0]) / (ts.at(-1) - ts[0] || 1)) * (W - 9);
  const Y = (v) => 3 + (1 - (v - lo) / (hi - lo || 1)) * (H - 6);
  const d = ts.map((t, i) => `${X(t).toFixed(1)},${Y(vs[i]).toFixed(1)}`).join('L');
  return `<svg class="spark" viewBox="0 0 ${W} ${H}" aria-hidden="true"><path d="M${d}"/><circle cx="${X(ts.at(-1)).toFixed(1)}" cy="${Y(vs.at(-1)).toFixed(1)}" r="3"/></svg>`;
}
```

- [ ] **Step 6: Write `web/app.js`**

```js
import { fmtNum, fmtPeriod, lineChart, sparkline, stackChart } from './charts.js';

const GROUPS = ['Energie', 'Wirtschaft', 'Arbeit', 'Demografie & Rente', 'Migration', 'Sicherheit'];
const WORDS = { worse: 'schlechter', better: 'besser', same: 'unverändert' };
const ARROW = {
  up: '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M8 13V3M4 7l4-4 4 4" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>',
  down: '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M8 3v10M4 9l4 4 4-4" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>',
};

const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
const slug = (s) => s.toLowerCase().replace(/[^a-z]+/g, '-');
const val = (pair, t) => (pair ? `${fmtNum(pair[1], t.decimals ?? 1)}${t.suffix ?? ''}` : '–');
const stamp = (iso) => new Intl.DateTimeFormat('de-DE', { timeZone: 'Europe/Berlin', dateStyle: 'medium', timeStyle: 'short' }).format(new Date(iso));

async function getJSON(path) {
  const res = await fetch(path, { cache: 'no-cache' });
  if (!res.ok) throw new Error(`${path}: HTTP ${res.status}`);
  return res.json();
}

function trend(t) {
  if (!t.direction) return '<span class="dir same">kein Vergleich</span>';
  const arrow = t.latest[1] > t.previous[1] ? ARROW.up : t.latest[1] < t.previous[1] ? ARROW.down : '';
  return `<span class="dir ${t.direction}">${t.direction === 'same' ? '' : arrow}${WORDS[t.direction]}</span>`;
}

function renderHero(index) {
  const L = index.level;
  document.getElementById('stand').textContent = `Stand ${stamp(index.generated_at)}`;
  document.getElementById('level').textContent = L.level;
  const extra = [L.better ? `${L.better} besser` : '', L.same ? `${L.same} unverändert` : ''].filter(Boolean).join(', ');
  document.getElementById('level-text').textContent =
    `${L.name}: ${L.worse} von ${L.total} Themen sind schlechter als vor einem Jahr${extra ? `, ${extra}` : ''}.`;
  document.querySelectorAll('#scale li').forEach((li, i) => {
    li.classList.toggle('on', i + 1 === L.level);
    li.classList.toggle('past', i + 1 < L.level);
  });
  document.title = `Notstandsstufe ${L.level}/5 – Lagebild Deutschland`;
  document.getElementById('health').textContent = `${index.healthy} von ${index.topics.length} Quellen aktuell.`;
}

function renderList(index) {
  const rows = [];
  for (const g of GROUPS) {
    const topics = index.topics.filter((t) => t.group === g);
    if (!topics.length) continue;
    rows.push(`<tr class="grp"><td colspan="5">${esc(g)}</td></tr>`);
    for (const t of topics) {
      const cell = (pair) => (pair ? `${esc(val(pair, t))}<span class="sub">${esc(fmtPeriod(pair[0]))}</span>` : '–');
      rows.push(`<tr>
        <td><a href="#t-${esc(t.id)}">${esc(t.title)}</a>${t.stale ? '<span class="sub">veraltet</span>' : ''}</td>
        <td>${t.spark?.length > 1 ? sparkline(t.spark) : ''}</td>
        <td class="num">${cell(t.previous)}</td>
        <td class="num cur">${cell(t.latest)}</td>
        <td>${trend(t)}</td></tr>`);
    }
  }
  document.querySelector('#list tbody').innerHTML = rows.join('');
}

function table(doc, title) {
  const lines = doc.series.filter((s) => s.kind !== 'stack');
  const maps = lines.map((s) => new Map(s.points));
  const periods = [...new Set(lines.flatMap((s) => s.points.map(([p]) => p)))].sort().reverse().slice(0, 500);
  const head = lines.map((s) => `<th scope="col">${esc(s.name || title)}</th>`).join('');
  const body = periods.map((p) => `<tr><td>${esc(fmtPeriod(p))}</td>${maps.map((m) => `<td>${m.has(p) ? esc(fmtNum(m.get(p), doc.decimals ?? 1)) : ''}</td>`).join('')}</tr>`).join('');
  return `<details><summary>Tabelle</summary><div class="scroll"><table><thead><tr><th scope="col">Zeitraum</th>${head}</tr></thead><tbody>${body}</tbody></table></div></details>`;
}

async function fillCard(t, card) {
  let doc = null;
  try {
    doc = await getJSON(`data/${t.id}.json`);
  } catch {
    doc = null;
  }
  const main = doc?.series?.[0]?.points ?? [];
  const src = doc?.source ?? {};
  const stacks = doc?.series?.filter((s) => s.kind === 'stack') ?? [];
  const lines = doc?.series?.filter((s) => s.kind !== 'stack') ?? [];
  const actual = lines.filter((s) => s.kind === 'actual');
  const legendItems = stacks.length ? stacks.map((s, i) => [s.name, `var(--s${i + 1})`])
    : actual.length > 1 ? actual.map((s, i) => [s.name, i === 0 ? 'var(--s3)' : 'var(--s2)']) : [];
  const badges = [
    doc?.label ? `<span class="badge">${esc(doc.label)}</span>` : '',
    doc?.stale ? '<span class="badge warn">veraltet</span>' : '',
    doc?.error && main.length ? '<span class="badge warn">letzter Abruf fehlgeschlagen</span>' : '',
  ].join('');
  const facts = (doc?.facts ?? []).map(([k, v]) => `<span>${esc(k)}: <b>${esc(v)}</b></span>`).join('');
  const legend = legendItems.map(([n, c]) => `<span><i style="background:${c}"></i>${esc(n)}</span>`).join('');
  const link = src.url ? `<a href="${esc(src.url)}" rel="noopener">${esc(src.name)}${src.dataset ? ` · ${esc(src.dataset)}` : ''}</a>` : esc(src.name);
  card.innerHTML = `<h3>${esc(t.title)}</h3>
    ${doc?.headline ? `<p class="headline">${esc(doc.headline)}</p>` : ''}
    <p class="unit">${esc(t.unit)}</p>
    ${badges ? `<div class="badges">${badges}</div>` : ''}
    ${facts ? `<p class="facts">${facts}</p>` : ''}
    ${legend ? `<div class="legend">${legend}</div>` : ''}
    ${main.length ? '<div class="fig"></div>' : `<div class="na"><span>Daten gerade nicht verfügbar.</span>${src.url ? `<a href="${esc(src.url)}" rel="noopener">Zur Quelle</a>` : ''}</div>`}
    ${main.length ? table(doc, t.title) : ''}
    <p class="src">Quelle: ${link}${src.license ? ` · ${esc(src.license)}` : ''}${doc?.last_ok ? ` · abgerufen ${esc(stamp(doc.last_ok))}` : ''}</p>`;
  if (!main.length) return;
  const fig = card.querySelector('.fig');
  if (stacks.length) stackChart(fig, stacks, { decimals: 1, suffix: ' GW' });
  else lineChart(fig, lines, { decimals: doc.decimals ?? 1, suffix: doc.suffix ?? '' });
}

function renderGroups(index) {
  const groups = GROUPS.filter((g) => index.topics.some((t) => t.group === g));
  document.getElementById('groups').innerHTML = groups.map((g) => `
    <section aria-labelledby="g-${slug(g)}">
      <h2 id="g-${slug(g)}">${esc(g)}</h2>
      <div class="grid">${index.topics.filter((t) => t.group === g)
        .map((t) => `<article class="card" id="t-${esc(t.id)}"><h3>${esc(t.title)}</h3></article>`).join('')}</div>
    </section>`).join('');
  return Promise.all(index.topics.map((t) => fillCard(t, document.getElementById(`t-${t.id}`))));
}

async function init() {
  let index;
  try {
    index = await getJSON('data/index.json');
  } catch {
    document.getElementById('level-text').textContent = 'Die Daten konnten gerade nicht geladen werden. Bitte später erneut versuchen.';
    return;
  }
  renderHero(index);
  renderList(index);
  await renderGroups(index);
  if (location.hash) document.querySelector(location.hash)?.scrollIntoView();
}

init();
```

- [ ] **Step 7: Write `web/impressum.html`**

```html
<!doctype html>
<html lang="de">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Impressum – Lagebild Deutschland</title>
<link rel="icon" href="data:,">
<link rel="stylesheet" href="style.css">
</head>
<body>
<main class="wrap foot">
  <h1>Impressum</h1>
  <p>Diese Seite ist eine Vorschau. Die Angaben nach § 5 DDG und § 18 MStV werden vor dem öffentlichen Start ergänzt.</p>
  <p><a href="./">Zurück zum Lagebild</a></p>
</main>
</body>
</html>
```

- [ ] **Step 8: Ignore local tooling and artefacts**

Append to `.gitignore`:
```
node_modules
artifacts/
```

- [ ] **Step 9: Run the page check**

Run: `node tests/page_check.mjs`
Expected: `page check passed: desktop + phone`. Open `artifacts/desktop.png` and `artifacts/phone.png` with the Read tool and look at them: hero level and counts, list with sparklines, every card has a chart or the „nicht verfügbar“ box, no text overlapping, no clipped labels. Fix and rerun until both are clean.

- [ ] **Step 10: Commit**

```bash
git add web/index.html web/style.css web/charts.js web/app.js web/impressum.html web/fonts tests/page_check.mjs .gitignore
git commit -m "feat(web): dashboard page with alert level, list and charts"
```

---

### Task 8: Workflows, README and spec touch-ups

**Files:**
- Create: `.github/workflows/test.yml`, `.github/workflows/fetch.yml`, `.github/workflows/pages.yml`
- Modify: `README.md` (replace), `docs/superpowers/specs/2026-12-10-nationaler-notstand-design.md` (two sentences)

- [ ] **Step 1: `.github/workflows/test.yml`**

```yaml
name: test
on:
  pull_request:
  push:
    branches: [master]
    paths-ignore: ["web/data/**"]
permissions:
  contents: read
jobs:
  unit:
    runs-on: ubuntu-24.04
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - run: python -m unittest discover -s tests -t . -v
  page:
    runs-on: ubuntu-24.04
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-node@v4
        with:
          node-version: "22"
      - run: npm install --no-save --no-package-lock playwright@1.65.1
      - run: npx playwright install --with-deps chromium
      - run: node tests/page_check.mjs
      - if: always()
        uses: actions/upload-artifact@v4
        with:
          name: screenshots
          path: artifacts/
          if-no-files-found: ignore
```

- [ ] **Step 2: `.github/workflows/fetch.yml`**

```yaml
name: fetch
on:
  schedule:
    - cron: "0 5 * * *"
  workflow_dispatch:
permissions:
  contents: write
concurrency:
  group: fetch
  cancel-in-progress: false
jobs:
  fetch:
    runs-on: ubuntu-24.04
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - name: Fetch all topics
        run: python -m fetch.main --out web/data
        env:
          AGSI_KEY: ${{ secrets.AGSI_KEY }}
          GENESIS_USER: ${{ secrets.GENESIS_USER }}
          GENESIS_PASSWORD: ${{ secrets.GENESIS_PASSWORD }}
      - name: Commit data
        run: |
          git config user.name "github-actions[bot]"
          git config user.email "41898282+github-actions[bot]@users.noreply.github.com"
          git add web/data
          if git diff --cached --quiet; then echo "no changes"; exit 0; fi
          git commit -m "data: $(date -u +%F)"
          git push origin HEAD:master
```

(The bot identity is set only inside the runner; it never touches anyone's local git config.)

- [ ] **Step 3: `.github/workflows/pages.yml`**

```yaml
name: pages
on:
  workflow_dispatch:
permissions:
  contents: read
  pages: write
  id-token: write
concurrency:
  group: pages
  cancel-in-progress: true
jobs:
  deploy:
    runs-on: ubuntu-24.04
    environment:
      name: github-pages
      url: ${{ steps.deploy.outputs.page_url }}
    steps:
      - uses: actions/checkout@v4
      - uses: actions/configure-pages@v5
      - uses: actions/upload-pages-artifact@v3
        with:
          path: web
      - id: deploy
        uses: actions/deploy-pages@v4
```

- [ ] **Step 4: `README.md`**

```markdown
# Nationaler Notstand – Lagebild Deutschland

Ein Dashboard mit schlechten Nachrichten aus echten Daten: Energie, Wirtschaft, Arbeit,
Demografie und Rente, Migration, Sicherheit. Jede Zahl kommt aus einer amtlichen oder
wissenschaftlichen Quelle und ist mit Quelle und Datum verlinkt.

## So funktioniert es

- `fetch/` holt jeden Morgen um 05:00 UTC alle Themen (GitHub Action `fetch`), prüft sie und
  schreibt `web/data/*.json`. Fällt eine Quelle aus, bleiben die letzten guten Daten stehen.
- `web/` ist eine statische Seite ohne Build-Schritt; sie liest nur `web/data/`.
- Die Notstandsstufe ist der Anteil der Themen, die schlechter sind als vor einem Jahr.
- Handgepflegte Jahreswerte (Rente, Kriminalstatistik) stehen in `manual/*.csv`, mit Quelle pro Zeile.

## Lokal

    python3 -m unittest discover -s tests -t .
    python3 -m fetch.main --out web/data        # alle Themen neu holen
    python3 -m http.server -d web 8000          # dann http://localhost:8000

Design: `docs/superpowers/specs/2026-12-10-nationaler-notstand-design.md`.

## Lizenz

Code: MIT. Daten: Lizenz der jeweiligen Quelle (Eurostat, SMARD und Energy-Charts: CC BY 4.0).
```

- [ ] **Step 5: Spec touch-ups** in `docs/superpowers/specs/2026-12-10-nationaler-notstand-design.md`

In "Errors and freshness", replace the bullet that starts with "Before writing, `validate.py` checks:" with:
```markdown
- Before writing, `validate.py` checks: periods ascending, numeric values,
  per-topic plausible range, and no jump > 50 % against the previous run's
  value for the same period (values below 1 skip the jump check). A failed
  check keeps the previous file and records `error`. Age is not a rejection
  reason; it only sets `stale`.
```
and replace the `stale` bullet with:
```markdown
- `stale` is set when the newest period is older than the topic's
  `stale_after_days` (daily 7, monthly 120, quarterly 270, yearly 900: Eurostat
  publishes yearly data with up to two years' delay); the card and row show
  „veraltet“. Stale topics still count in the level.
```
In "Comparison, alert level, headlines", append to the Headlines bullet: `Daily topics use only the year-ago change (daily data is too noisy for the other templates).`

- [ ] **Step 6: Full local check**

Run: `python3 -m unittest discover -s tests -t . -v && node tests/page_check.mjs`
Expected: all unit tests OK, then `page check passed: desktop + phone`.

- [ ] **Step 7: Commit**

```bash
git add .github README.md docs/superpowers/specs/2026-12-10-nationaler-notstand-design.md
git commit -m "ci: tests, daily data job and Pages fallback; README"
```

---

## Appendix: manual CSVs

Verified on 2026-12-10 against the primary publications. Empty cells mean "no final value yet"; `manual.column()` skips them.

**`manual/rente.csv`.** Source: DRV "Rentenversicherung in Zeitreihen 2026", Stand 19.10.2026.
- `beitragssatz_pct`: p. 260, the rate as of 1 January.
- `rentenniveau_pct`: p. 256, "Sicherungsniveau vor Steuern". The definition changed in 2019 and 2021, and the 2021 value is revision-affected.
- `bundeszuschuss_mrd_eur`: p. 243, Bundeszuschüsse insgesamt (allgemein + zusätzlich + Erhöhungsbetrag), Ist values in Mio. € ÷ 1000.
- Rentenversicherungsbericht 2025 (BT-Drs. 21/3080) gives the same Beitragssatz and Sicherungsniveau for 2010–2025.
- 2026: only the subsidy forecast exists, so that cell stays empty. The 48.0 is the statutory Haltelinie value published in the Zeitreihen.

```csv
year,beitragssatz_pct,rentenniveau_pct,bundeszuschuss_mrd_eur,source
2010,19.9,51.6,58.980,https://www.deutsche-rentenversicherung.de/SharedDocs/Downloads/DE/Statistiken-und-Berichte/statistikpublikationen/rv_in_zeitreihen.html
2011,19.9,50.1,58.882,https://www.deutsche-rentenversicherung.de/SharedDocs/Downloads/DE/Statistiken-und-Berichte/statistikpublikationen/rv_in_zeitreihen.html
2012,19.6,49.4,60.018,https://www.deutsche-rentenversicherung.de/SharedDocs/Downloads/DE/Statistiken-und-Berichte/statistikpublikationen/rv_in_zeitreihen.html
2013,18.9,48.9,59.852,https://www.deutsche-rentenversicherung.de/SharedDocs/Downloads/DE/Statistiken-und-Berichte/statistikpublikationen/rv_in_zeitreihen.html
2014,18.9,48.1,61.335,https://www.deutsche-rentenversicherung.de/SharedDocs/Downloads/DE/Statistiken-und-Berichte/statistikpublikationen/rv_in_zeitreihen.html
2015,18.7,47.7,62.433,https://www.deutsche-rentenversicherung.de/SharedDocs/Downloads/DE/Statistiken-und-Berichte/statistikpublikationen/rv_in_zeitreihen.html
2016,18.7,48.1,64.469,https://www.deutsche-rentenversicherung.de/SharedDocs/Downloads/DE/Statistiken-und-Berichte/statistikpublikationen/rv_in_zeitreihen.html
2017,18.7,48.3,67.793,https://www.deutsche-rentenversicherung.de/SharedDocs/Downloads/DE/Statistiken-und-Berichte/statistikpublikationen/rv_in_zeitreihen.html
2018,18.6,48.1,69.505,https://www.deutsche-rentenversicherung.de/SharedDocs/Downloads/DE/Statistiken-und-Berichte/statistikpublikationen/rv_in_zeitreihen.html
2019,18.6,48.2,72.305,https://www.deutsche-rentenversicherung.de/SharedDocs/Downloads/DE/Statistiken-und-Berichte/statistikpublikationen/rv_in_zeitreihen.html
2020,18.6,48.2,75.302,https://www.deutsche-rentenversicherung.de/SharedDocs/Downloads/DE/Statistiken-und-Berichte/statistikpublikationen/rv_in_zeitreihen.html
2021,18.6,49.4,78.867,https://www.deutsche-rentenversicherung.de/SharedDocs/Downloads/DE/Statistiken-und-Berichte/statistikpublikationen/rv_in_zeitreihen.html
2022,18.6,48.1,81.024,https://www.deutsche-rentenversicherung.de/SharedDocs/Downloads/DE/Statistiken-und-Berichte/statistikpublikationen/rv_in_zeitreihen.html
2023,18.6,48.2,84.258,https://www.deutsche-rentenversicherung.de/SharedDocs/Downloads/DE/Statistiken-und-Berichte/statistikpublikationen/rv_in_zeitreihen.html
2024,18.6,48.0,87.774,https://www.deutsche-rentenversicherung.de/SharedDocs/Downloads/DE/Statistiken-und-Berichte/statistikpublikationen/rv_in_zeitreihen.html
2025,18.6,48.0,93.177,https://www.deutsche-rentenversicherung.de/SharedDocs/Downloads/DE/Statistiken-und-Berichte/statistikpublikationen/rv_in_zeitreihen.html
2026,18.6,48.0,,https://www.deutsche-rentenversicherung.de/SharedDocs/Downloads/DE/Statistiken-und-Berichte/statistikpublikationen/rv_in_zeitreihen.html
```

**`manual/pks.csv`.** Source: BKA file "T01-ZR-Bund-Fälle", V1.1 of 08.04.2026.
- Columns: "Straftaten insgesamt" (key `------`) and "Gewaltkriminalität" (key `892000`), as recorded cases.
- The 2025 values match the PKS 2025 IMK-Bericht.
- Since the cannabis law of 01.04.2024, the total for 2024 and 2025 is not comparable with earlier years. The violent-crime series is not affected, which is why the chart uses it.

```csv
year,straftaten_gesamt,gewaltkriminalitaet,source
2010,5933278,201243,https://www.bka.de/DE/AktuelleInformationen/StatistikenLagebilder/PolizeilicheKriminalstatistik/PKS2025/pksTabellen_Interpretationshilfen/Zeitreihen/zeitreihen_node.html
2011,5990679,197030,https://www.bka.de/DE/AktuelleInformationen/StatistikenLagebilder/PolizeilicheKriminalstatistik/PKS2025/pksTabellen_Interpretationshilfen/Zeitreihen/zeitreihen_node.html
2012,5997040,195143,https://www.bka.de/DE/AktuelleInformationen/StatistikenLagebilder/PolizeilicheKriminalstatistik/PKS2025/pksTabellen_Interpretationshilfen/Zeitreihen/zeitreihen_node.html
2013,5961662,184847,https://www.bka.de/DE/AktuelleInformationen/StatistikenLagebilder/PolizeilicheKriminalstatistik/PKS2025/pksTabellen_Interpretationshilfen/Zeitreihen/zeitreihen_node.html
2014,6082064,180955,https://www.bka.de/DE/AktuelleInformationen/StatistikenLagebilder/PolizeilicheKriminalstatistik/PKS2025/pksTabellen_Interpretationshilfen/Zeitreihen/zeitreihen_node.html
2015,6330649,181386,https://www.bka.de/DE/AktuelleInformationen/StatistikenLagebilder/PolizeilicheKriminalstatistik/PKS2025/pksTabellen_Interpretationshilfen/Zeitreihen/zeitreihen_node.html
2016,6372526,193542,https://www.bka.de/DE/AktuelleInformationen/StatistikenLagebilder/PolizeilicheKriminalstatistik/PKS2025/pksTabellen_Interpretationshilfen/Zeitreihen/zeitreihen_node.html
2017,5761984,188946,https://www.bka.de/DE/AktuelleInformationen/StatistikenLagebilder/PolizeilicheKriminalstatistik/PKS2025/pksTabellen_Interpretationshilfen/Zeitreihen/zeitreihen_node.html
2018,5555520,185377,https://www.bka.de/DE/AktuelleInformationen/StatistikenLagebilder/PolizeilicheKriminalstatistik/PKS2025/pksTabellen_Interpretationshilfen/Zeitreihen/zeitreihen_node.html
2019,5436401,181054,https://www.bka.de/DE/AktuelleInformationen/StatistikenLagebilder/PolizeilicheKriminalstatistik/PKS2025/pksTabellen_Interpretationshilfen/Zeitreihen/zeitreihen_node.html
2020,5310621,176672,https://www.bka.de/DE/AktuelleInformationen/StatistikenLagebilder/PolizeilicheKriminalstatistik/PKS2025/pksTabellen_Interpretationshilfen/Zeitreihen/zeitreihen_node.html
2021,5047860,164646,https://www.bka.de/DE/AktuelleInformationen/StatistikenLagebilder/PolizeilicheKriminalstatistik/PKS2025/pksTabellen_Interpretationshilfen/Zeitreihen/zeitreihen_node.html
2022,5628584,197202,https://www.bka.de/DE/AktuelleInformationen/StatistikenLagebilder/PolizeilicheKriminalstatistik/PKS2025/pksTabellen_Interpretationshilfen/Zeitreihen/zeitreihen_node.html
2023,5940667,214099,https://www.bka.de/DE/AktuelleInformationen/StatistikenLagebilder/PolizeilicheKriminalstatistik/PKS2025/pksTabellen_Interpretationshilfen/Zeitreihen/zeitreihen_node.html
2024,5837445,217277,https://www.bka.de/DE/AktuelleInformationen/StatistikenLagebilder/PolizeilicheKriminalstatistik/PKS2025/pksTabellen_Interpretationshilfen/Zeitreihen/zeitreihen_node.html
2025,5508559,212335,https://www.bka.de/DE/AktuelleInformationen/StatistikenLagebilder/PolizeilicheKriminalstatistik/PKS2025/pksTabellen_Interpretationshilfen/Zeitreihen/zeitreihen_node.html
```
