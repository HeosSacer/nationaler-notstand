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
