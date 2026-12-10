# Nationaler Notstand – Lagebild Deutschland

Ein Dashboard mit schlechten Nachrichten aus echten Daten: Energie, Wirtschaft, Arbeit,
Demografie und Rente, Migration, Sicherheit. Jede Zahl kommt aus einer amtlichen oder
wissenschaftlichen Quelle und ist mit Quelle und Datum verlinkt.

## So funktioniert es

- `fetch/` holt jeden Morgen gegen 05:00 UTC (05:17) alle Themen (GitHub Action `fetch`), prüft sie und
  schreibt `web/data/*.json`. Fällt eine Quelle aus, bleiben die letzten guten Daten stehen.
- Überarbeitet eine Quelle ihre Historie um mehr als 50 %, lehnt die Plausibilitätsprüfung die neuen
  Daten ab und behält die alte Datei. Um die Revision zu übernehmen, `web/data/<id>.json` in einem
  Pull Request löschen; der nächste Lauf schreibt das Thema neu.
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
