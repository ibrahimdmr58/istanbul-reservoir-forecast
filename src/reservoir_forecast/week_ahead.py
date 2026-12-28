"""Forecast the coming seven days with real weather forecasts, and test it on archived ones.

The daily model is applied day after day; the weather it needs for the coming days comes from a
weather forecast. The test uses only forecasts issued before the start day B: for the day B + j the
one issued j + 1 days earlier. The interval is calibrated on the DSI series (2024-2025) and tested
on the days since April 2026. The model itself was trained on data up to February 2024.
"""
import json

import joblib
import numpy as np
import pandas as pd

from . import config as c
from .chain import MAX_STEPS, fill_gaps
from .dsi_test import read_series
from .long_range import HORIZONS, NEAR_DAYS, WeatherWindows, build_state, live_forecast

FIELDS = ["precip_mm", "snow_cm", "et0_mm", "temp_mean_c"]


def read_past_forecasts(days):
    """{lead: table of the weather forecast issued `lead` days before each day}; mean of the points."""
    names = c.WEATHER_COLUMNS | {"precipitation": "precip_mm", "snowfall": "snow_cm", "temperature_2m": "temp_mean_c"}
    t = pd.read_csv(c.RAW / c.FILE_PAST_FORECASTS, parse_dates=["date"])
    # As on the page: the mean of the two weather models, or the one that is there.
    t["precipitation"] = t[["precipitation", "precipitation_second"]].clip(lower=0).mean(axis=1)
    mean = t.rename(columns=names).groupby(["lead", "date"])[FIELDS].mean()
    return {lead: mean.loc[lead].reindex(days) for lead in range(1, MAX_STEPS + 1)}


def average_weather(daily):
    """The usual weather of each calendar day before the test years."""
    past = daily.loc[:"2023", FIELDS]
    mean = past.groupby(np.minimum(past.index.day_of_year, 365)).mean().rolling(15, center=True, min_periods=1).mean()
    return pd.DataFrame(mean.loc[np.minimum(daily.index.day_of_year, 365)].to_numpy(), daily.index, FIELDS)


def week_features(level, forecast, weather, future, k):
    """Inputs for the day B + k; rows are start days B.

    level: measured occupancy (short gaps filled); forecast: {step: earlier steps of this forecast};
    weather: measured weather, used up to B - 1; future(j): weather expected for the day B + j.
    """
    def before(j):  # occupancy j days before the target
        return forecast[k - j] if j < k else level.shift(j - k)

    def on(field, j):  # weather j days before the target
        return future(k - j)[field].shift(j - k) if j <= k else weather[field].shift(j - k)

    def total(field, days):  # weather of the last `days` days before the target
        if days <= k:
            return sum(on(field, j) for j in range(1, days + 1))
        measured = weather[field].cumsum()
        return measured.shift(1) - measured.shift(days - k + 1) + sum(on(field, j) for j in range(1, k + 1))

    angle = 2 * np.pi * (level.index + pd.Timedelta(days=k)).day_of_year / 365.25
    return pd.DataFrame({
        "level": before(1),
        **{f"change_{j}": before(j) - before(j + 1) for j in range(1, 8)},
        "change_mean7": (before(1) - before(8)) / 7,
        **{f"rain_{j}": on("precip_mm", j) for j in range(1, 6)},
        **{f"rain_sum{n}": total("precip_mm", n) for n in (7, 14, 30, 90)},
        "snow_sum7": total("snow_cm", 7), "et0_1": on("et0_mm", 1), "temp_1": on("temp_mean_c", 1),
        "season_sin": np.sin(angle), "season_cos": np.cos(angle)}, index=level.index)


def week_forecasts(package, measured, weather, future):
    """Forecasts for B + 1 ... B + 7 from every measured day B; rows are (step, B)."""
    level = fill_gaps(measured)
    forecast, parts, below, above = {}, {}, 0, 0
    for k in range(1, MAX_STEPS + 1):
        x = week_features(level, forecast, weather, future, k)[package["columns"]]
        x = x[x.notna().all(axis=1) & measured.notna()]
        middle, low, high = (package[name].predict(x) for name in ("model", "low", "high"))
        below = pd.Series(np.maximum(middle - low + package["margin"], 0), x.index) + below
        above = pd.Series(np.maximum(high + package["margin"] - middle, 0), x.index) + above
        forecast[k] = (x["level"] + middle).clip(0, 100).reindex(measured.index)
        parts[k] = pd.DataFrame({"forecast": forecast[k], "below": below, "above": above,
                                 "actual": measured.shift(-k), "start": measured})
    return pd.concat(parts, names=["step", "date"]).dropna()


def compare(package, measured, daily, leads):
    """The same start days with three kinds of weather."""
    weather, usual = daily[FIELDS], average_weather(daily)
    main = week_forecasts(package, measured, weather, lambda j: leads[j + 1])
    others = {
        "average_weather": week_forecasts(package, measured, weather, lambda j: usual if j else leads[1]),
        "known_weather": week_forecasts(package, measured, weather, lambda j: weather)}
    for name, t in others.items():
        main[name] = t["forecast"].reindex(main.index)
    return main.dropna()


def ratio(t):
    return np.maximum((t["forecast"] - t["actual"]) / t["below"].clip(lower=1e-6),
                      (t["actual"] - t["forecast"]) / t["above"].clip(lower=1e-6))


def score(t, scale):
    def mae(column):
        return (t[column] - t["actual"]).abs().groupby("step").mean().round(2)

    inside = ratio(t) <= t.index.get_level_values("step").map(scale)
    return pd.DataFrame({
        "days": t.groupby("step").size(), "model": mae("forecast"), "average_weather": mae("average_weather"),
        "known_weather": mae("known_weather"), "unchanged": mae("start"),
        "coverage_pct": (inside.groupby("step").mean() * 100).round(1)}).to_dict("index")


def long_range_gain(package, measured, daily, leads):
    """Does the weather forecast for the first days help 30-90 days ahead?"""
    near = sum(leads[j + 1][["precip_mm", "et0_mm"]].shift(-j) for j in range(1, NEAR_DAYS + 1)).to_numpy().T
    x, windows = build_state(daily.assign(occupancy_total=measured)), WeatherWindows(daily)
    result = {}
    for h in (10, 20, *HORIZONS):
        t = pd.DataFrame({"past_years": live_forecast(package, x, windows, h)["forecast"],
                          "forecast": live_forecast(package, x, windows, h, near)["forecast"],
                          "actual": measured.shift(-h)}).dropna()
        result[h] = {"days": len(t), **{col: round(float((t[col] - t["actual"]).abs().mean()), 2)
                                        for col in ("past_years", "forecast")}}
    return result


def main():
    daily = c.read_daily()
    package, long_range = joblib.load(c.MODELS / "daily.joblib"), joblib.load(c.MODELS / "long_range.joblib")
    if package["feature_options"]:
        raise ValueError("week_features was not written for this model")
    leads = read_past_forecasts(daily.index)
    dsi = read_series("dsi_official")[:"2025-12-31"].reindex(daily.index)
    new = daily["occupancy_total"].where(daily.index >= c.FIRST_2026_DAY)

    calibration, test = (compare(package, measured, daily, leads) for measured in (dsi, new))
    scale = ratio(calibration).groupby("step").quantile(0.8).round(3).to_dict()
    report = {
        "scale": scale, "dsi_2024_2025": score(calibration, scale), "since_2026": score(test, scale),
        "long_range": {"dsi_2024_2025": long_range_gain(long_range, dsi, daily, leads),
                       "since_2026": long_range_gain(long_range, new, daily, leads)}}
    (c.REPORTS / "week_ahead.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    for name in ("dsi_2024_2025", "since_2026"):
        print(f"{name}\n{pd.DataFrame(report[name]).T}\n{pd.DataFrame(report['long_range'][name]).T}")
