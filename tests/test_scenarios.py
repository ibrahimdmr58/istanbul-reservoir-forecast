"""Long-range forecasts and scenarios give sensible values."""
import numpy as np
import pandas as pd

from reservoir_forecast import scenarios
from reservoir_forecast.long_range import WeatherWindows, conditional_input

DAY = pd.Timestamp("2022-06-15")


def test_weather_window(daily):
    total = WeatherWindows(daily).window(pd.DatetimeIndex([DAY]), 30)[0][0]
    days = slice(DAY + pd.Timedelta(days=1), DAY + pd.Timedelta(days=30))
    assert np.isclose(total, daily.loc[days, "precip_mm"].sum())


def test_scenarios(daily, long_range_package):
    s = scenarios.run_scenarios(long_range_package, daily, scenarios.starting_state(daily, DAY))
    values = np.array(s["values"])
    assert values.shape == (21, len(s["factors"]), len(s["steps"]))  # weather of 2001-2021
    assert values.min() >= 0 and values.max() <= 100
    assert (np.diff(values, axis=1) >= -1e-9).all()  # more rain never lowers the occupancy


def test_occupancy_falls_in_a_winter_without_rain(daily, long_range_package):
    q = conditional_input(scenarios.starting_state(daily, "2021-12-24"), 90, 0.0, 90.0)
    assert -40 < long_range_package["balance"].predict(q)[0] < -10


def test_forecast_lies_inside_its_interval(daily, long_range_package):
    for p in scenarios.forecast_path(long_range_package, daily, scenarios.starting_state(daily, DAY)):
        assert p["low"] <= p["forecast"] <= p["high"]
