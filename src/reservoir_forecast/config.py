"""Shared paths, constants and source addresses."""
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data" / "raw"
PROCESSED = ROOT / "data" / "processed"
LIVE = ROOT / "data" / "live"
REPORTS = ROOT / "reports"
FIGURES = REPORTS / "figures"
MODELS = ROOT / "models"
DEMO = ROOT / "demo"

# Maximum storage volumes (m3), published by ISKI.
CAPACITY_M3 = {
    "omerli": 235_371_000,
    "darlik": 107_500_000,
    "elmali": 9_600_000,
    "terkos": 162_241_000,
    "alibey": 34_143_000,
    "buyukcekmece": 148_943_000,
    "sazlidere": 88_730_000,
    "istrancalar": 6_231_000,
    "kazandere": 17_424_000,
    "pabucdere": 58_500_000,
}
DAMS = list(CAPACITY_M3)

# Weather points (latitude, longitude) that represent the catchments.
WEATHER_POINTS = {
    "omerli": (41.07, 29.39),
    "darlik": (41.12, 29.57),
    "terkos": (41.40, 28.47),
    "istranca": (41.62, 28.02),
    "buyukcekmece": (41.17, 28.53),
}
# The weather point closest to each dam.
DAM_POINTS = {
    "omerli": "omerli", "darlik": "darlik", "elmali": "omerli", "terkos": "terkos", "alibey": "terkos",
    "buyukcekmece": "buyukcekmece", "sazlidere": "buyukcekmece", "istrancalar": "istranca",
    "kazandere": "istranca", "pabucdere": "istranca",
}
# Open-Meteo variable -> column name in our tables.
WEATHER_COLUMNS = {
    "temperature_2m_mean": "temp_mean_c",
    "temperature_2m_max": "temp_max_c",
    "precipitation_sum": "precip_mm",
    "snowfall_sum": "snow_cm",
    "et0_fao_evapotranspiration": "et0_mm",
}
WEATHER_START = "2000-08-01"

OPEN_METEO_ARCHIVE = "https://archive-api.open-meteo.com/v1/archive"
OPEN_METEO_PAST_FORECASTS = "https://previous-runs-api.open-meteo.com/v1/forecast"
OPEN_METEO_FORECAST = "https://api.open-meteo.com/v1/forecast"
# Rain is the mean of the default model of Open-Meteo and this second one.
SECOND_WEATHER_MODEL = "ecmwf_ifs025"
OCCUPANCY_API = "https://www.dolulukorani.com/api/v1/provinces/istanbul"
DAM_API = "https://www.dolulukorani.com/api/v1/dams"
DAM_API_IDS = {dam: dam for dam in DAMS} | {"pabucdere": "papucdere"}
IBB_API = "https://data.ibb.gov.tr/api/3/action/datastore_search"
IBB_POPULATION_ID = "da5a16eb-50a2-4264-88d1-92e4a859a8f7"

# Raw IBB files keep the names they have on the portal.
FILE_DAMS = "İstanbul Barajları Günlük Doluluk Oranları.csv"
FILE_TOTAL = "Baraj Doluluk Oranı.csv"
FILE_RAIN = "İstanbul Barajlarına Düşen Yağış Ve Günlük.csv"
FILE_MONTHLY = "İstanbul'a Verilen Temiz Su Miktarları.csv"
FILE_YEARLY = "1991 Yılından İtibaren İstanbul Yıllık Su.csv"
FILE_DISTRICT_OLD = "İlçe Bazında Su Tüketim Miktarı 2000-2015.csv"
FILE_DISTRICT_NEW = "İlçe Bazında Su Tüketim Miktarı 2015-2022.csv"
FILE_DISTRICT_2023 = "İlçe Bazında Su Tüketim Miktarı 2023.csv"
# Files written by download.py.
FILE_WEATHER = "open_meteo_daily.csv"
FILE_PAST_FORECASTS = "open_meteo_past_forecasts.csv"
FILE_OCCUPANCY_HISTORY = "dolulukorani_istanbul_history.json"
FILE_DAMS_2026 = "dolulukorani_dams_history.json"
FILE_POPULATION = "ibb_population.csv"

LAST_IBB_DAY = pd.Timestamp("2024-02-19")    # the tested models never train on anything later
FIRST_2026_DAY = pd.Timestamp("2026-04-16")  # start of the dolulukorani.com series


def read_table(name, **kwargs):
    """Read a processed table."""
    return pd.read_csv(PROCESSED / f"{name}.csv", encoding="utf-8-sig", **kwargs)


def read_daily():
    """The main daily table, indexed by date."""
    return read_table("istanbul_daily", parse_dates=["date"], index_col="date")
