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
