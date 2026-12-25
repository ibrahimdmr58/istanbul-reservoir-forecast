"""No model input may contain information from the future."""
import numpy as np
import pandas as pd
import pytest

from reservoir_forecast import long_range
from reservoir_forecast.chain import forecast_chain
from reservoir_forecast.daily_model import CANDIDATES, build_features, rolling_scale
from reservoir_forecast.dam_model import dam_features
from reservoir_forecast.week_ahead import FIELDS, week_forecasts

DAY = pd.Timestamp("2022-02-10")


def corrupt_from(table, day):
    broken = table.copy()
    broken.loc[day:, broken.select_dtypes("number").columns] = 9999.0
    return broken


@pytest.mark.parametrize("options", [options for _, options in CANDIDATES.values()])
def test_daily_features_do_not_see_the_target_day(daily, options):
    g = daily.loc["2021":"2022"]
    before = build_features(g, **options).loc[:DAY]
    pd.testing.assert_frame_equal(before, build_features(corrupt_from(g, DAY), **options).loc[:DAY])


def test_daily_features_do_use_the_previous_day(daily):
    # Shows that the test above does not pass by accident.
    g = daily.loc["2021":"2022"]
    changed = g.copy()
    changed.loc[DAY - pd.Timedelta(days=1), "occupancy_total"] += 5
    assert np.isclose((build_features(g).loc[DAY] - build_features(changed).loc[DAY])["level"], -5)


def test_long_range_state_does_not_see_the_future(daily):
    broken = corrupt_from(daily, DAY + pd.Timedelta(days=1))
    pd.testing.assert_frame_equal(long_range.build_state(daily).loc[:DAY], long_range.build_state(broken).loc[:DAY])


def test_training_targets_end_before_the_cutoff(daily):
    """Changing the occupancy after the cutoff must not change the training data."""
    cutoff = pd.Timestamp("2015-01-01")
    weather = long_range.WeatherWindows(daily)
    broken = daily.copy()
    broken.loc[cutoff:, "occupancy_total"] = 0.0
    (q1, y1), (q2, y2) = (long_range.conditional_examples(long_range.build_state(g), g, weather, cutoff)
                          for g in (daily, broken))
    assert len(q1) > 1000
    pd.testing.assert_frame_equal(q1, q2)
    pd.testing.assert_series_equal(y1, y2)


def test_chain_ignores_measurements_after_its_start(daily, daily_package):
    """A forecast three days ahead must not use the two measurements in between."""
    g = daily.loc["2021-06":"2022-03"]
    broken = g.copy()
    broken.loc[DAY - pd.Timedelta(days=2):, "occupancy_total"] += 7
    p = daily_package
    a, b = (forecast_chain([p["model"], p["low"], p["high"]], t, [DAY], p["margin"], steps=3)[3].loc[DAY]
            for t in (g, broken))
    pd.testing.assert_series_equal(a, b)


def test_dam_features_do_not_see_the_target_day(daily):
    g = daily.loc["2021":"2022"]
    broken = corrupt_from(g, DAY)
    pd.testing.assert_frame_equal(dam_features(g, "omerli").loc[:DAY], dam_features(broken, "omerli").loc[:DAY])


def test_week_ahead_uses_only_what_was_known(daily, daily_package):
    """Neither measurements after the start day nor weather measured from the start day on may matter."""
    g = daily.loc["2021-06":"2022-03"]
    broken = g.copy()
    broken.loc[DAY:, FIELDS] = 99.0
    broken.loc[DAY + pd.Timedelta(days=1):, "occupancy_total"] = 5.0
    a, b = (week_forecasts(daily_package, t["occupancy_total"], t[FIELDS], lambda j: g[FIELDS])
            .xs(DAY, level="date")["forecast"] for t in (g, broken))
    assert len(a) == 7
    pd.testing.assert_series_equal(a, b)


def test_interval_scale_does_not_use_its_own_day():
    ratio = pd.Series(np.linspace(0, 2, 40))
    changed = ratio.copy()
    changed.iloc[-1] = 99
    assert rolling_scale(ratio).iloc[-1] == rolling_scale(changed).iloc[-1]
