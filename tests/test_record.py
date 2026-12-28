"""Rules of the forecast log: never changed, never recorded late, never made up."""
import json
from datetime import datetime

import numpy as np
import pandas as pd
import pytest

from reservoir_forecast import config as c
from reservoir_forecast import record as r


def at(text):
    return datetime.fromisoformat(text).replace(tzinfo=r.TURKEY)


class ConstantModel:
    def __init__(self, value):
        self.value = value

    def predict(self, x):
        return np.full(len(x), self.value)


@pytest.fixture
def world(tmp_path, monkeypatch):
    """Replace the outside world; the test controls the clock and the measurement."""
    w = {"now": at("2026-12-24T23:00"), "date": "2026-12-24", "value": 74.18, "long_range": 70.0}
    days = pd.date_range("2026-09-23", "2026-12-31")
    weather = pd.DataFrame(1.0, index=days, columns=list(c.WEATHER_COLUMNS.values()))
    w["history"] = {"2026-12-22": 74.6, "2026-12-23": 74.5}
    w["package"] = {"model": ConstantModel(-0.2), "low": ConstantModel(-0.4), "high": ConstantModel(0.1),
                    "margin": 0.0, "feature_options": {}, "trained_until": "2024-02-19",
                    "columns": ["level", "change_1", "rain_sum90"]}

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return w["now"]

    def path(package, table, x):
        date = "2026-12-25" if x == "2026-12-24" else "2027-03-01"
        return [{"days": h, "date": date, "forecast": w["long_range"], "low": 50, "high": 90} for h in (10, 30, 60, 90)]

    monkeypatch.setattr(r, "datetime", Clock)
    monkeypatch.setattr(r, "LOG", tmp_path / "log.json")
    monkeypatch.setattr(r, "SITE_DATA", tmp_path / "data.js")
    monkeypatch.setattr(r.joblib, "load", lambda _: w["package"])
    monkeypatch.setattr(r, "live_weather", lambda: weather)
    monkeypatch.setattr(r, "extend_weather", lambda live: live)
    monkeypatch.setattr(r, "measurement_history", lambda: dict(w["history"]))
    monkeypatch.setattr(r, "latest_measurement", lambda: {
        "date": w["date"], "value": w["value"], "measured_at": w["date"] + "T09:18:00+03:00"})
    monkeypatch.setattr(r.scenarios, "run_scenarios", lambda *_: {})
    monkeypatch.setattr(r.scenarios, "starting_state", lambda table, day: day)
    monkeypatch.setattr(r.scenarios, "forecast_path", path)
    w["log"] = lambda: json.loads((tmp_path / "log.json").read_text("utf-8"))
    w["page"] = lambda: json.loads((tmp_path / "data.js").read_text("utf-8").split("=", 1)[1].rstrip(";\n"))
    return w


def test_records_a_forecast_for_tomorrow(world):
    r.main()
    forecasts = world["log"]()["forecasts"]
    assert list(forecasts) == ["2026-12-25"]
    assert forecasts["2026-12-25"]["forecast"] == 73.98
    assert forecasts["2026-12-25"]["same_change"] == 73.86


def test_interval_scale_is_recorded(world):
    days = [f"2026-12-{day:02d}" for day in range(1, 25)]
    # Every actual value lay two interval widths above the forecast.
    tested = pd.DataFrame({"forecast": 70.0, "low": 69.8, "high": 70.2, "same_change": 70.0}, index=days)
    series = dict.fromkeys(days, 70.4)
    assert r.interval_scale(tested, {"forecasts": {}}, series, "2026-12-25") == 2.0
    r.main()
    assert world["log"]()["forecasts"]["2026-12-25"]["interval_scale"] > 0


def test_recorded_forecast_never_changes(world):
    r.main()
    first = world["log"]()["forecasts"]
    world["package"]["model"] = ConstantModel(+3.0)
    world["now"] = at("2026-12-24T23:30")
    r.main()
    assert world["log"]()["forecasts"] == first


def test_nothing_is_recorded_late(world):
    world["now"] = at("2026-12-25T10:00")  # the source still shows yesterday's measurement
    r.main()
    assert world["log"]()["forecasts"] == {} and world["log"]()["long_range"] == {}
    assert "too late" in world["page"]()["status"]


def test_missing_history_gives_no_forecast(world):
    del world["history"]["2026-12-23"]
    r.main()
    assert world["log"]()["forecasts"] == {}


def test_error_is_computed_the_next_day(world):
    r.main()
    world.update(now=at("2026-12-25T22:00"), date="2026-12-25", value=74.08)
    r.main()
    assert world["page"]()["summary_recorded"] == {"days": 1, "model": 0.1, "same_change": 0.22}
    assert sorted(world["log"]()["forecasts"]) == ["2026-12-25", "2026-12-26"]


def test_recorded_and_backtested_days_are_kept_apart(world):
    r.main()
    rows = {row["date"]: row for row in world["page"]()["days"]}
    assert rows["2026-12-25"]["recorded"] and rows["2026-12-25"]["actual"] is None
    assert not rows["2026-12-24"]["recorded"]


def test_long_range_is_recorded_once_and_scored(world):
    r.main()
    world["long_range"] = 10.0
    r.main()
    horizons = world["log"]()["long_range"]["2026-12-24"]["horizons"]
    assert set(horizons) == {"30", "60", "90"} and horizons["30"]["forecast"] == 70.0
    world.update(now=at("2026-12-25T10:00"), date="2026-12-25", value=74.0)
    r.main()
    assert world["page"]()["long_range_recorded"]["30"] == {"count": 1, "mae": 4.0}


@pytest.mark.parametrize("second, expected", [
    ([3.0, 6.0], [2.0, 4.0]), ([3.0, None], [2.0, 2.0]), (None, [1.0, 2.0]),
    ([-0.2, 6.0], [0.5, 4.0])])
def test_rain_is_the_mean_of_two_weather_models(monkeypatch, second, expected):
    """A missing day or a missing second model must not leave a gap."""
    def answer(url, daily, models=None, **params):
        if models and not second:
            raise r.requests.ConnectTimeout("no answer")
        rain = second if models else [1.0, 2.0]
        values = {v: rain if v == "precipitation_sum" else [0.0, 0.0] for v in daily.split(",")}
        return [{"daily": {"time": ["2026-12-24", "2026-12-25"], **values}} for _ in c.WEATHER_POINTS]

    monkeypatch.setattr(r, "get_json", answer)
    table = r.live_weather()
    assert table["precip_mm"].tolist() == expected and list(table) == list(c.WEATHER_COLUMNS.values())
