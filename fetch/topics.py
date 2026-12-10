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
    future = [p for p in projection if p[0] > actual[-1][0]]
    if not future:
        raise ValueError("Projektion proj_23ndbi lieferte keine Jahre nach " + actual[-1][0])
    projection = [actual[-1]] + future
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
    return Fetched(series=[{"name": "", "kind": "actual", "points": points}], pair=rolling_pair(points, 30),
                   window_days=30)


SMARD = {"name": "SMARD (Bundesnetzagentur)", "dataset": "Großhandelspreis DE/LU", "license": "CC BY 4.0",
         "url": "https://www.smard.de/home/marktdaten"}
ENERGY_CHARTS = {"name": "Energy-Charts (Fraunhofer ISE)", "dataset": "public_power", "license": "CC BY 4.0",
                 "url": "https://www.energy-charts.info/charts/power/chart.htm?l=de&c=DE"}

TOPICS = [
    Topic("strommix", "Energie", "Strommix: fossiler Anteil",
          "Anteil fossiler Kraftwerke an der öffentlichen Nettostromerzeugung · Vergleich: 30-Tage-Mittel"
          " · Grafik: letzte 7 Tage in GW",
          "daily", "up", ENERGY_CHARTS, (0, 100), 7, energycharts.strommix, suffix=" %"),
    Topic("strompreis", "Energie", "Strompreis an der Börse",
          "Day-Ahead-Großhandelspreis je Liefertag, Tagesmittel in €/MWh · Vergleich: 30-Tage-Mittel",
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
