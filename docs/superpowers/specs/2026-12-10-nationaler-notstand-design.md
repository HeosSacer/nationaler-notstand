# Nationaler Notstand — design

Date: 2026-12-10 · Status: approved in brainstorm, awaiting spec review
Style canvas: https://claude.ai/artifact/1iRiX6mJhJaemXxBgHLcXz

## Goal

A public, cheap dashboard of Germany's bad news: graphs over time for energy,
economy, jobs, demographics, pensions, migration and crime, with a doom tone
("schlimmer als Twitter") and **every number real, sourced and dated**. Side
project of Heos and Bender.

Out of scope (YAGNI): user accounts, comments, share images, an English
version, alerts or notifications, a data download API.

## Decisions

| Topic | Decision |
|---|---|
| Look | Style C on top (alert level + indicator list), style A below (one chart card per topic). Dark charcoal `#15171a`, amber `#ffb000` for "worse", text `#ecebe6`; Space Grotesk + IBM Plex Mono, self-hosted (no Google Fonts requests: GDPR). |
| Honesty | Every topic is shown. Topics that improved count as "besser". Headlines are computed from the data and must be literally true. Substitute indicators carry a visible label. |
| Language | German only. No cookies, no tracking, no third-party requests from the page. |
| Repo | `HeosSacer/nationaler-notstand`, public, default branch `master`. Code changes via PRs that the user merges; the data bot commits straight to `master`. |
| Data | A GitHub Action fetches all sources daily at 05:00 UTC and commits `web/data/*.json`. API keys are repo secrets. |
| Hosting | One small VPS (chosen: "Cloud server S", 2 vCPU, 4 GB RAM, 100 GB NVMe, €4.99/month, first month €2.99; no Plesk; Debian 12 or Ubuntu 24.04). Caddy serves `web/` with automatic HTTPS; the VPS pulls the repo every 10 minutes. Cloudflare as DNS in proxy mode for cache and to hide the IP. |
| Fallback | A manually started GitHub Pages workflow publishes `web/` if the VPS is down; also used as preview before the VPS exists. |
| Code licence | MIT. Data stays under each source's licence (named in the footer). |

## Architecture

```
fetch/                 Python 3.12, standard library only
  http.py              GET with 60 s timeout, 3 retries, backoff
  eurostat.py          JSON-stat → [[period, value], …]
  energycharts.py      public_power → stacked power mix
  smard.py             chart_data index + series files
  agsi.py              gas storage (needs AGSI_KEY)
  genesis.py           Destatis GENESIS tables (needs GENESIS_USER / GENESIS_PASSWORD)
  manual.py            reads manual/*.csv
  topics.py            the catalogue below: source call, unit, group, worse direction
  compare.py           year-ago comparison, alert level, headline templates
  validate.py          plausibility checks
  main.py              runs every topic, writes web/data/, never stops on one failure
manual/
  rente.csv            year, rentenniveau_pct, beitragssatz_pct, bundeszuschuss_mrd_eur, source
  pks.csv              year, straftaten_gesamt, gewaltkriminalitaet, source
web/
  index.html app.js charts.js style.css fonts/
  data/                generated: <topic>.json + index.json
tests/                 unittest, fixtures/ with saved API responses
.github/workflows/
  test.yml             on PR: python -m unittest, headless page check
  fetch.yml            cron 05:00 UTC + manual: fetch → validate → commit if changed
  pages.yml            manual only: publish web/ to GitHub Pages
deploy/vps/
  setup.sh             installs caddy + git, user `notstand`, clone to /srv/notstand,
                       ufw 22/80/443, systemd units below
  Caddyfile            <domain> { root * /srv/notstand/web; file_server; encode zstd gzip }
  notstand-pull.{service,timer}    git pull --ff-only every 10 min
  notstand-fetch.{service,timer}   optional local collector (disabled by default)
```

Flow: Action 05:00 UTC → `fetch/main.py` → `web/data/*.json` → commit
`data: YYYY-MM-DD` to `master` → VPS pull timer → Caddy → Cloudflare (cache
10 min) → visitor.

Until a domain exists, the VPS answers on `<ip>.sslip.io` with automatic HTTPS.

## Topic catalogue

All Eurostat queries verified on 2026-12-09 (API is free, no key, CORS open).
Rows marked *verify* name sources whose exact table or filter ID the
implementation plan must confirm first.

| id | Group | Title (German) | Source and query | Freq. | Worse when |
|---|---|---|---|---|---|
| strommix | Energie | Strommix: Anteil fossil | Energy-Charts `public_power?country=de` (CC BY 4.0) | 15 min | fossil share of the last 30 days > same 30 days a year ago |
| strompreis | Energie | Strompreis (Day-Ahead) | SMARD filter 4169, region DE, hourly | hourly | 30-day mean > year-ago 30-day mean |
| gasspeicher | Energie | Gasspeicher-Füllstand | AGSI+ `agsi.gie.eu/api?country=de`, header `x-key` | daily | fill % < same day last year; chart shows the 5-year min–max band |
| inflation | Wirtschaft | Inflation | Eurostat `prc_hicp_minr` geo=DE coicop18=TOTAL unit=RCH_A | monthly | higher |
| industrie | Wirtschaft | Industrieproduktion | Eurostat `sts_inpr_m` geo=DE nace_r2=C s_adj=SCA unit=I21 indic_bt=PRD | monthly | lower |
| industriejobs | Wirtschaft | Industrie-Beschäftigung | Eurostat `sts_inlb_m` geo=DE nace_r2=C s_adj=SCA unit=I21 indic_bt=EMP | monthly | lower · label „Ersatzgröße für Entlassungen“ |
| insolvenzen | Wirtschaft | Insolvenzen | Eurostat `sts_rb_q` geo=DE indic_bt=BKRT nace_r2=B-S_X_O_S94 s_adj=SCA unit=I21; with GENESIS: monthly counts (*verify* table) | quarterly / monthly | higher |
| stillgelegt | Wirtschaft | Unternehmen, die aufgehört haben zu produzieren | GENESIS Gewerbeanzeigen: Betriebsaufgaben, shown against company insolvencies (*verify* tables) | monthly | higher · label „Näherung: Betriebsaufgaben ohne Insolvenz“ · hidden until GENESIS works |
| schulden | Wirtschaft | Staatsschulden in % des BIP | Eurostat `gov_10q_ggdebt` geo=DE unit=PC_GDP sector=S13 na_item=GD | quarterly | higher |
| arbeitslos | Arbeit | Arbeitslosigkeit | Eurostat `une_rt_m` geo=DE s_adj=SA age=TOTAL sex=T unit=PC_ACT; with GENESIS: registered unemployed (*verify* 13211 table) | monthly | higher |
| altenquotient | Demografie & Rente | Ü65 je 100 Erwerbsfähige | Eurostat `demo_pjanind` indic_de=OLDDEP1 + `proj_23ndbi` projection=BSL (dashed after 2025, to 2070) | yearly | higher |
| geburten | Demografie & Rente | Kinder pro Frau | Eurostat `demo_find` indic_de=TOTFERRT | yearly | lower |
| rente | Demografie & Rente | Rente: Niveau, Beitrag, Bundeszuschuss | `manual/rente.csv` (DRV „Rentenversicherung in Zeitreihen“, Bundeshaushalt) | yearly | Bundeszuschuss higher |
| auswanderung | Migration | Auswanderung Deutscher | Eurostat `migr_emi1ctz` geo=DE citizen=NAT age=TOTAL sex=T agedef=COMPLET unit=NR | yearly | higher |
| bildung_herkunft | Migration | Geringe Qualifikation nach Geburtsland | Eurostat `edat_lfs_9912` geo=DE isced11=ED0-2 age=Y25-64 sex=T unit=PC, c_birth=NEU27_2020_FOR vs NAT | yearly | non-EU-born share higher · label „Bestand, keine Zuzüge“ |
| toetungen | Sicherheit | Vorsätzliche Tötungsdelikte je 100.000 | Eurostat `crim_off_cat` geo=DE iccs=ICCS0101 unit=P_HTHAB | yearly | higher |
| kriminalitaet | Sicherheit | Straftaten und Gewaltkriminalität | `manual/pks.csv` (BKA PKS Zeitreihen) | yearly | Gewaltkriminalität higher |

Without the AGSI key and GENESIS account, 15 topics work: `gasspeicher` and
`stillgelegt` stay hidden, and `insolvenzen`/`arbeitslos` use Eurostat only.

No official series exists for migration flows by qualification or for layoffs;
the two labelled substitutes above are the honest replacements.

## Comparison, alert level, headlines

- **Comparison:** latest period against the same period one year earlier
  (same month, quarter or year; for daily data the nearest day within ±3 days;
  for 15-min/hourly data the 30-day means). A change smaller than 0.5 %
  relative is "unverändert".
- **Alert level:** share = worse ÷ topics with a comparison.
  ≤ 20 % → 1 Ruhig, ≤ 40 % → 2 Beobachten, ≤ 60 % → 3 Angespannt,
  ≤ 80 % → 4 Ernst, > 80 % → 5 Notstand. The hero shows the counts
  ("12 von 15 Themen schlechter, 3 besser").
- **Headlines:** each card picks the strongest true statement from fixed
  templates, each checked against the series: "−X % seit dem Hoch MM/YYYY",
  "N Perioden in Folge gestiegen/gefallen", "höchster/niedrigster Wert seit
  YYYY", "Prognose YYYY: X". If none applies, the headline states the change
  against last year. Daily topics use only the year-ago change (daily data is
  too noisy for the other templates).

## Data format

`web/data/<id>.json`:
```json
{
  "id": "industrie", "group": "Wirtschaft", "title": "Industrieproduktion",
  "unit": "Index 2021 = 100", "frequency": "monthly", "label": null,
  "source": {"name": "Eurostat", "dataset": "sts_inpr_m", "url": "…", "license": "CC BY 4.0"},
  "series": [{"name": "Verarbeitendes Gewerbe", "kind": "actual", "points": [["2015-01", 101.4], …]}],
  "comparison": {"latest": ["2026-10", 90.0], "previous": ["2025-10", 92.3], "direction": "worse"},
  "headline": "−19 % seit dem Hoch 11/2017",
  "fetched_at": "2026-12-10T05:00:12Z", "last_ok": "2026-12-10T05:00:12Z",
  "stale": false, "error": null
}
```
`web/data/index.json` holds `generated_at`, `level`, counts and one summary row
per topic (id, group, title, latest, previous, direction, stale, error,
sparkline points) so the top of the page renders from one request.

## Page

1. Status bar: „LAGEBILD DEUTSCHLAND“ and „Stand 10.12.2026, 06:00“.
2. Hero: „Notstandsstufe X / 5“, counts, five-step bar, the rule in one line.
3. Indicator list grouped by topic group: name and unit, sparkline, value a
   year ago, current value, „schlechter“ (amber, arrow icon) or „besser“
   (grey). A row links to its card. On phones the list scrolls inside its box.
4. Chart cards per group, two columns (one on phones): headline, unit line,
   SVG chart with a hover crosshair and tooltip, a „Tabelle“ toggle showing the
   data as a table, source link with date, substitute label if any.
   Special charts: gas fill level over the 5-year min–max band; power mix as
   7-day stacked areas (erneuerbar / fossil / sonstige); projections dashed.
5. Footer: sources and licences, „Alle Zahlen echt“, data health
   („15 von 15 Quellen aktuell“), link to the repo, Impressum link.

Charts are hand-written SVG (no chart library), following the dataviz rules:
2 px lines, recessive grid, one axis per chart, text in text colours, palettes
checked with the dataviz validator.

## Errors and freshness

- Each topic runs on its own; one failure never stops the others.
- Before writing, `validate.py` checks: periods ascending, numeric values,
  per-topic plausible range, and no jump > 50 % against the previous run's
  value for the same period (values below 1 skip the jump check). A failed
  check keeps the previous file and records `error`. Age is not a rejection
  reason; it only sets `stale`.
- `stale` is set when the newest period is older than the topic's
  `stale_after_days` (daily 7, monthly 120, quarterly 270, yearly 900: Eurostat
  publishes yearly data with up to two years' delay); the card and row show
  „veraltet“. Stale topics still count in the level.
- The page renders each topic independently; a missing file shows „Daten
  gerade nicht verfügbar“ with the source link.
- A failed workflow emails the repo owner (GitHub default).
- VPS: a failed `git pull --ff-only` is logged; Caddy keeps serving the old files.

## Testing

- `tests/`: one test module per source parser against saved responses in
  `tests/fixtures/` (no network); golden cases for comparison, alert level and
  every headline template; validation rejects bad data and keeps old files.
- `fetch.yml` has a manual "live" mode that hits every real API.
- Page: headless Chromium opens `web/` at 1280 px and 390 px, fails on console
  errors or horizontal overflow, and saves screenshots for the PR.
- CI on GitHub-hosted runners (free for public repos).

## Build order

1. Scaffold, fetchers for the 15 keyless topics, page, `test.yml`, `fetch.yml`,
   `pages.yml` → preview on GitHub Pages.
2. AGSI and GENESIS topics once the key and account exist.
3. `deploy/vps/` and go-live on the VPS behind Cloudflare.

## Open items for the user

1. AGSI key: register at agsi.gie.eu → `gh secret set AGSI_KEY -R HeosSacer/nationaler-notstand`.
2. GENESIS account at genesis.destatis.de → secrets `GENESIS_USER`, `GENESIS_PASSWORD`.
3. Domain on Cloudflare.
4. VPS ordered without Plesk; give Claude SSH access (or add it to Tailscale).
5. Bender's GitHub username (collaborator).
6. Impressum: whose details (§ 5 DDG / § 18 MStV likely apply; not legal advice), or a c/o address service. Needed before go-live.
