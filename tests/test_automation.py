"""The scheduled jobs run without anyone watching: they must not lose data or publish a worse model."""
import numpy as np
import pandas as pd
import pytest
import requests

from reservoir_forecast import config as c
from reservoir_forecast import download, long_range
from reservoir_forecast import live_models as lm
from reservoir_forecast.download import merge_days


class LastChange:
    """A quick stand-in for the trees: repeats the previous change, times what it learned."""

    def fit(self, x, y):
        self.factor = float((x["change_1"].fillna(0) * y).sum() / (x["change_1"].fillna(0) ** 2).sum())
        return self

    def predict(self, x):
        return self.factor * x["change_1"].fillna(0).to_numpy()


@pytest.fixture
def table():
    """Smooth old measurements, a gap, and new ones after it."""
    days = pd.date_range("2023-10-01", "2026-09-30", name="date")
    x = pd.DataFrame({"change_1": np.sin(np.arange(len(days)) / 9), "change_7": 0.0, "rain_sum90": 1.0}, days)
    y = 0.8 * x["change_1"]
    y[(days > c.LAST_IBB_DAY) & (days < c.FIRST_2026_DAY)] = np.nan
    return x, y


def test_retrained_model_is_used_when_it_is_good(table):
    x, y = table
    fixed = LastChange().fit(x, y.fillna(0) * 0)  # learned nothing
    report, rows = lm.retrain(LastChange, fixed, x, y)
    assert report["used"] == "retrained" and report["trained_until"] == "2026-09-30"
    assert report["last_30_days"]["forecasts"] == 30 and rows.sum() == y.notna().sum()


def test_fixed_model_stays_when_the_new_data_misleads(table):
    x, y = table
    fixed = LastChange().fit(x[: c.LAST_IBB_DAY], y[: c.LAST_IBB_DAY])
    broken = y.copy()
    broken[c.FIRST_2026_DAY: "2026-08-15"] *= -20  # for example a source that changes its units
    report, rows = lm.retrain(LastChange, fixed, x, broken)
    assert rows is None and report["used"] == "fixed" and report["trained_until"] == "2024-02-19"


def test_check_never_trains_on_the_days_it_is_scored_on(table):
    x, y = table
    seen = []

    class Spy(LastChange):
        def fit(self, x, y):
            seen.append(x.index.max())
            return super().fit(x, y)

    start = pd.Timestamp("2026-09-01")
    errors = lm.compare(Spy, LastChange().fit(x, y.fillna(0)), x, y, start, start + pd.Timedelta(days=30))
    assert seen == [pd.Timestamp("2026-08-31")] and errors.index.min() == start


def test_published_models_know_the_recent_measurements(live_package, daily_package):
    assert daily_package["trained_until"] == str(c.LAST_IBB_DAY.date())
    assert live_package["trained_until"] >= daily_package["trained_until"]
    assert live_package["columns"] == daily_package["columns"]


def test_days_dropped_by_the_source_are_kept():
    old = [{"date": "2026-04-16", "v": 1}, {"date": "2026-04-17", "v": 2}]
    new = [{"date": "2026-04-18", "v": 4}, {"date": "2026-04-17", "v": 3}]
    assert merge_days(old, new) == [old[0], new[1], new[0]]


def test_each_year_uses_only_the_weather_of_earlier_years(daily, long_range_package):
    """Days of two years are forecast together, as happens in the tests from 2027 on."""
    weather = long_range.WeatherWindows(daily)
    x = long_range.build_state(daily)
    days = pd.DatetimeIndex(["2021-06-10", "2022-06-10"])
    together = long_range.live_forecast(long_range_package, x.loc[days], weather, 30)
    alone = pd.concat([long_range.live_forecast(long_range_package, x.loc[[day]], weather, 30) for day in days])
    pd.testing.assert_frame_equal(together, alone)


def test_unreachable_ibb_portal_keeps_the_saved_file(tmp_path, monkeypatch):
    def no_answer(*args, **params):
        raise requests.ConnectTimeout("no answer")

    monkeypatch.setattr(c, "RAW", tmp_path)
    monkeypatch.setattr(download, "get_json", no_answer)
    with pytest.raises(requests.ConnectTimeout):  # nothing to fall back on
        download.download_ibb("id", "population.csv")
    (tmp_path / "population.csv").write_text("saved", encoding="utf-8")
    assert "saved file is kept" in download.download_ibb("id", "population.csv")
    assert (tmp_path / "population.csv").read_text(encoding="utf-8") == "saved"
    with pytest.raises(requests.ConnectTimeout):  # the measurements themselves must never fail silently
        download.download_occupancy()
