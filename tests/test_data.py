"""The processed tables pass every data quality check, and the checks can fail."""
import pandas as pd
import pytest

from reservoir_forecast import config as c
from reservoir_forecast.quality import CHECKS, load


@pytest.fixture(scope="module")
def tables():
    return load()


@pytest.mark.parametrize("name", CHECKS)
def test_quality_check(tables, name):
    assert CHECKS[name](tables)


def test_checks_catch_a_corrupted_day(tables):
    broken = tables["daily"].copy()
    broken.loc["2023-04-05", "occupancy_total"] = 0.5
    assert not CHECKS["daily_change_is_plausible"](tables | {"daily": broken})


def test_district_analysis_is_complete():
    t = pd.read_csv(c.REPORTS / "districts.csv", encoding="utf-8-sig")
    assert t["district"].nunique() == len(t) == 39
    assert t.notna().all(axis=None)
    assert t["litres_per_person_day"].between(80, 350).all()
    assert set(t["group"]) == {1, 2, 3, 4}


def test_use_per_person_matches_city_total():
    """The population-weighted district mean must be close to the value from the city total."""
    t = pd.read_csv(c.REPORTS / "districts.csv", encoding="utf-8-sig")
    population = t["population_2023"].sum()
    from_districts = (t["litres_per_person_day"] * t["population_2023"]).sum() / population
    city = c.read_table("yearly_water").set_index("year").loc[2021:2023, "consumption_m3"].mean()
    assert abs(from_districts / (city * 1000 / 365 / population) - 1) < 0.05
