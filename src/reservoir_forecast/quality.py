"""Data quality checks. The pipeline stops if one fails; the test suite runs them too."""
import json

import pandas as pd

from . import config as c

CHECKS = {}


def check(function):
    CHECKS[function.__name__] = function
    return function


def load():
    return {"daily": c.read_daily(), "district": c.read_table("district_yearly"),
            "monthly": c.read_table("monthly_supply"), "yearly": c.read_table("yearly_water")}


@check
def days_are_unique_and_continuous(t):
    d = t["daily"].index
    return d.is_unique and len(d) == (d[-1] - d[0]).days + 1


@check
def no_missing_day_in_ibb_period(t):
    return t["daily"].loc[:c.LAST_IBB_DAY, "occupancy_total"].notna().all()


@check
def source_gap_is_left_empty(t):
    return t["daily"].loc["2024-02-20":"2026-04-15", "occupancy_total"].isna().all()


@check
def occupancy_is_a_percentage(t):
    cols = [col for col in t["daily"] if col.startswith("occupancy_") and col != "occupancy_source"]
    values = t["daily"][cols]
    return len(cols) == 11 and values.min().min() >= 0 and values.max().max() <= 100.5


@check
def daily_change_is_plausible(t):
    # An unrepaired 2023 block or the 2007-12-25 record would show up as a jump of 30+ points.
    return t["daily"]["occupancy_total"].diff().abs().max() < 12


@check
def total_matches_published_total(t):
    p = pd.read_csv(c.RAW / c.FILE_TOTAL, encoding="utf-8-sig").drop_duplicates("DATE", keep="last")
    p = p.set_index(pd.to_datetime(p["DATE"]))["GENERAL_DAM_OCCUPANCY_RATE"]
    gap = (t["daily"]["occupancy_total"] - p).abs().dropna()
    return gap.median() < 0.01 and (gap > 0.6).sum() <= 1  # only 2020-01-07


@check
def daily_and_monthly_supply_agree(t):
    monthly = t["monthly"].set_index(["year", "month"])["m3"]
    d = t["daily"].loc["2011":"2023", "consumption_m3"]
    total = d.groupby([d.index.year, d.index.month]).sum()
    return len(total) == 156 and (total / monthly.reindex(total.index) - 1).abs().max() < 0.03


@check
def weather_is_complete(t):
    cols = [*c.WEATHER_COLUMNS.values(), *(f"precip_{p}_mm" for p in c.WEATHER_POINTS)]
    return t["daily"].loc[:"2026-12-01", cols].notna().all(axis=None)


@check
def every_year_has_39_districts(t):
    d = t["district"]
    return (not d.duplicated(["district", "year"]).any()
            and (d.groupby("year")["district"].nunique() == 39).all()
            and sorted(d["year"].unique()) == list(range(2005, 2024)))


@check
def population_matches_every_district(t):
    d = t["district"][t["district"]["year"] >= 2009]
    return d["population"].notna().all() and d.groupby("year")["population"].sum().between(12e6, 16.5e6).all()


@check
def district_sum_is_close_to_city_total(t):
    ratio = t["district"].groupby("year")["consumption_m3"].sum() / t["yearly"].set_index("year")["consumption_m3"]
    return ratio.dropna().between(0.82, 1.05).all()


@check
def known_errors_are_flagged(t):
    flagged = set(t["district"][t["district"]["suspicious"]].set_index(["district", "year"]).index)
    # The neighbours of a wrong year must not be flagged.
    return ({("BAHÇELİEVLER", 2014), ("KADIKÖY", 2013)} <= flagged
            and not {("BAHÇELİEVLER", 2013), ("BAHÇELİEVLER", 2015)} & flagged)


def main():
    tables = load()
    results = {name: bool(function(tables)) for name, function in CHECKS.items()}
    c.REPORTS.mkdir(exist_ok=True)
    (c.REPORTS / "data_quality.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    failed = [name for name, ok in results.items() if not ok]
    if failed:
        raise RuntimeError(f"Data quality checks failed: {', '.join(failed)}")
    print(f"{len(results)} data quality checks passed")
