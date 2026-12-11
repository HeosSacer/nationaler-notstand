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
    text = de(abs(value), decimals)
    if not text.strip("0,."):
        return text  # rounds to zero: no sign
    return ("+" if value > 0 else MINUS) + text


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


def year_back(day):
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
        target = year_back(date.fromisoformat(period))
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
    prev_end = year_back(end)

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


def _ordinal(period):
    """Step number of a yearly, quarterly or monthly period; consecutive periods differ by 1."""
    if "-Q" in period:
        year, quarter = period.split("-Q")
        return int(year) * 4 + int(quarter)
    if len(period) == 7:
        year, month = period.split("-")
        return int(year) * 12 + int(month)
    return int(period[:4])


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

    # Rules 1-3 describe a long-term worsening, so a topic that improved against a year ago skips them.
    improving = bool(comp) and comp["direction"] == "better"
    if frequency != "daily" and not improving:
        # 1. Distance from the best value (low when rising is bad, peak when falling is bad).
        best_period, best = (min if up else max)(reversed(points), key=lambda p: p[1])
        if best_period != latest_period:
            label = "Tief" if up else "Hoch"
            if rate and abs(latest - best) >= max(0.5, 10 ** -decimals):
                return f"{signed(latest - best, decimals)} Prozentpunkte seit dem {label} {fmt_period(best_period)}"
            if not rate and best > 0 and abs(latest - best) / best >= 0.10:
                return f"{signed((latest - best) / best * 100, 0)} % seit dem {label} {fmt_period(best_period)}"

        # 2. Worst value for at least five years, only while the latest point is worsening.
        worsened = len(points) >= 2 and (latest > points[-2][1] if up else latest < points[-2][1])
        if worsened:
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
            if (points[i][1] != points[i - 1][1] and (points[i][1] > points[i - 1][1]) == up
                    and _ordinal(points[i][0]) - _ordinal(points[i - 1][0]) == 1):
                streak += 1
            else:
                break
        if streak >= 3 and frequency in STEP_WORDS:
            return f"{streak} {STEP_WORDS[frequency]} in Folge {'gestiegen' if up else 'gefallen'}"

    # 4. Plain change against a year ago.
    if comp:
        if comp["direction"] == "same":
            return "Unverändert ggü. Vorjahr"
        new, old = comp["latest"][1], comp["previous"][1]
        if rate:
            return f"{signed(new - old, decimals)} Prozentpunkte ggü. Vorjahr"
        if old:
            return f"{signed((new - old) / abs(old) * 100, 1)} % ggü. Vorjahr"
    return f"Aktuell {de(latest, decimals)}{suffix}"
