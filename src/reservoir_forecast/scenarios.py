"""The 90-day forecast path from today and the "what if" scenarios.

Scenario: what happens if the next 90 days have the weather of a chosen past year, with rain
scaled up or down? Scenarios are not forecasts. The path uses the selected long-range model, the
scenarios use the water balance model.
"""
import numpy as np
import pandas as pd

from .long_range import (
    FIRST_WEATHER_YEAR,
    HORIZONS,
    NEAR_DAYS,
    STEPS,
    WeatherWindows,
    build_state,
    conditional_input,
    live_forecast,
)

RAIN_FACTORS = (0.5, 0.6, 0.7, 0.8, 0.9, 1.0, 1.1, 1.2, 1.3, 1.4, 1.5)
REQUIRED = ["level", "change30", "rain30", "rain90"]


def starting_state(table, day):
    """The state on the given day, or None if a required measurement is missing."""
    x = build_state(table).loc[[pd.Timestamp(day)]]
    return None if x[REQUIRED].isna().any(axis=None) else x


def forecast_path(package, table, x):
    """Forecast and 80% interval up to 90 days, in steps of ten days.

    The table may contain the weather forecast for the coming days; it is used when complete.
    """
    weather = WeatherWindows(table)
    near = weather.window(x.index, NEAR_DAYS)
    near = None if np.isnan(near).any() else near
    path = []
    for h in STEPS:
        f = live_forecast(package, x, weather, h, near).iloc[0]
        path.append({"days": h, "date": f"{x.index[0] + pd.Timedelta(days=h):%Y-%m-%d}", **f.round(1).to_dict()})
    return path


def run_scenarios(package, table, x):
    """Occupancy path for every past year and rain factor: values[year][factor][step]."""
    weather = WeatherWindows(table)
    inputs, years = [], []
    for year in range(FIRST_WEATHER_YEAR, x.index[0].year):
        windows = [weather.window_in_year(x.index, h, year) for h in STEPS]
        if any(np.isnan(w).any() for w in windows):
            continue
        years.append({"year": year, "rain_mm": round(float(windows[-1][0][0]))})
        for factor in RAIN_FACTORS:
            for h, (rain, et0) in zip(STEPS, windows, strict=True):
                inputs.append(conditional_input(x, h, rain * factor, et0))
    level = float(x["level"].iloc[0]) + package["balance"].predict(pd.concat(inputs))
    values = np.clip(level, 0, 100).round(1).reshape(len(years), len(RAIN_FACTORS), len(STEPS))
    return {"years": years, "factors": list(RAIN_FACTORS), "steps": list(STEPS), "values": values.tolist()}


def log_entry(path):
    """The 30/60/90-day forecasts kept in the forecast log."""
    return {str(p["days"]): {k: p[k] for k in ("date", "forecast", "low", "high")}
            for p in path if p["days"] in HORIZONS}
