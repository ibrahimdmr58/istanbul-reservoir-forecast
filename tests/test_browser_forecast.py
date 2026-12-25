"""The JavaScript forecasts on the page must equal those of the Python models."""
import json
import shutil
import subprocess
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import pytest

from reservoir_forecast import config as c
from reservoir_forecast import scenarios
from reservoir_forecast.chain import MAX_STEPS, forecast_chain
from reservoir_forecast.daily_model import rolling_scale
from reservoir_forecast.dam_model import all_dams
from reservoir_forecast.week_ahead import FIELDS, week_forecasts

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
LONG_RANGE_DAYS = ["2019-08-10", "2024-01-31", "2026-11-25", "2026-12-15"]
UNMEASURED_DAY = "2025-03-10"
WEEK_STARTS = [f"{day:%Y-%m-%d}" for day in pd.date_range("2022-01-05", "2023-12-15", freq="17D")]
RATIOS = np.random.default_rng(0).uniform(0, 3, 80).round(3).tolist()
DAM_DAYS = [*pd.date_range("2022-01-20", "2023-12-20", freq="29D"), pd.Timestamp("2026-12-17")]
DAM_CASES = [[dam, f"{day - pd.Timedelta(days=1):%Y-%m-%d}", f"{day:%Y-%m-%d}"] for dam in c.DAMS for day in DAM_DAYS]


def assert_equal_forecasts(browser, python, share=0.95, tolerance=0.005, largest=0.5):
    """Floating point noise can fall on the other side of a tree threshold; that must be rare and small.

    The models are retrained every month, so which forecasts are affected changes.
    """
    gap = np.abs(np.asarray(browser, float) - np.asarray(python, float))
    assert (gap < tolerance).mean() > share and gap.max() < largest, f"{(gap >= tolerance).mean():.2%}, {gap.max():.3f}"


@pytest.fixture(scope="module")
def results(daily, live_package, tmp_path_factory):
    g, p = daily[daily["precip_mm"].notna()], live_package
    targets = g.index[g.index.year.isin([2022, 2026])][::4]
    chain = forecast_chain([p["model"], p["low"], p["high"]], g.loc["2021":], targets, p["margin"])
    scale = json.loads((c.REPORTS / "chain.json").read_text())["scale"]
    expected = pd.concat({k: pd.DataFrame({
        "forecast": d["forecast"],
        "low": (d["forecast"] - scale[str(k)] * d["below"]).clip(0, 100),
        "high": (d["forecast"] + scale[str(k)] * d["above"]).clip(0, 100)}) for k, d in chain.items()},
        names=["steps"]).dropna()

    def text(day):
        return f"{day:%Y-%m-%d}"

    weather = g.loc["2021":].rename(columns={
        "precip_mm": "rain", "et0_mm": "et0", "snow_cm": "snow", "temp_mean_c": "temp"})
    weather = weather.rename(columns={f"precip_{p}_mm": f"rain{i}" for i, p in enumerate(c.WEATHER_POINTS)})
    fields = ["rain", "et0", "snow", "temp", *(f"rain{i}" for i in range(len(c.WEATHER_POINTS)))]
    data = {
        "series": {text(t): v for t, v in g["occupancy_total"].dropna().items()},
        "weather": {text(t): w for t, w in weather[fields].to_dict("index").items()},
        "daily": [[text(t - pd.Timedelta(days=k)), text(t)] for k, t in expected.index],
        "dam_series": {dam: {text(t): v for t, v in g[f"occupancy_{dam}"].dropna().items()} for dam in c.DAMS},
        "dams": DAM_CASES,
        "weeks": WEEK_STARTS,
        "ratios": [RATIOS[:n] for n in (10, 15, 22, 30, 80)],
        "long_range": [*LONG_RANGE_DAYS, UNMEASURED_DAY]}
    path = tmp_path_factory.mktemp("js") / "input.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    script = Path(__file__).with_name("browser_forecast.js")
    run = subprocess.run(["node", str(script), str(path)], capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert run.returncode == 0, run.stderr
    return expected, json.loads(run.stdout)


def test_daily_forecasts_are_equal(results):
    expected, js = results
    assert len(expected) > 500 and expected.index.get_level_values("steps").nunique() == MAX_STEPS
    assert all(js["daily"])
    assert_equal_forecasts(pd.DataFrame(js["daily"])[["forecast", "low", "high"]], expected, share=0.98)


def test_week_is_equal(results, daily, live_package):
    """With the measured weather as the forecast, the page must give the values of week_ahead.py."""
    scale = json.loads((c.REPORTS / "week_ahead.json").read_text())["scale"]
    g = daily.loc["2021":"2023"]
    week = week_forecasts(live_package, g["occupancy_total"], g[FIELDS], lambda j: g[FIELDS])
    width = np.array(list(scale.values()))
    pages, values = [], []
    for start, browser in zip(WEEK_STARTS, results[1]["weeks"], strict=True):
        t = week.xs(pd.Timestamp(start), level="date")
        values.append(pd.DataFrame({"forecast": t["forecast"], "low": t["forecast"] - width * t["below"],
                                 "high": t["forecast"] + width * t["above"]}).clip(0, 100))
        pages.append(pd.DataFrame(browser)[["forecast", "low", "high"]])
    # The noise of one day carries over to the following days.
    assert_equal_forecasts(pages, values, share=0.9)


def test_interval_scale_is_equal(results):
    for n, browser in zip((10, 15, 22, 30, 80), results[1]["scales"], strict=True):
        assert np.isclose(browser, rolling_scale(pd.Series([*RATIOS[:n], np.nan])).iloc[-1])


def test_dam_forecasts_are_equal(results, daily):
    package = joblib.load(c.MODELS / "dams_live.joblib")
    x, _ = all_dams(daily)
    rows = x.loc[[(dam, pd.Timestamp(target)) for dam, _, target in DAM_CASES], package["columns"]]
    expected = (rows["level"] + package["model"].predict(rows)).clip(0, 100)
    assert_equal_forecasts(results[1]["dams"], expected)


def test_long_range_and_scenarios_are_equal(results, daily, long_range_package):
    js = results[1]["longRange"]
    assert js[-1] is None and scenarios.starting_state(daily, UNMEASURED_DAY) is None
    columns = ["forecast", "low", "high"]
    for day, browser in zip(LONG_RANGE_DAYS, js[:-1], strict=True):
        x = scenarios.starting_state(daily, day)
        path = pd.DataFrame(scenarios.forecast_path(long_range_package, daily, x))
        assert_equal_forecasts(pd.DataFrame(browser["path"])[columns], path[columns], share=0.9, tolerance=0.06)
        s = scenarios.run_scenarios(long_range_package, daily, x)
        python_years, js_years = (pd.DataFrame(d["years"]).set_index("year")["rain_mm"]
                                  for d in (s, browser["scenarios"]))
        assert python_years.index.equals(js_years.index)
        assert (python_years - js_years).abs().max() <= 1  # rounding of values ending in .5
        assert_equal_forecasts(browser["scenarios"]["values"], s["values"], tolerance=0.06)
