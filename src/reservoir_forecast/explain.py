"""Explain the models with SHAP: how far does each input move a forecast?

SHAP splits a forecast into one contribution per input; the contributions add up to the forecast.
Inputs that say the same thing (such as the rain of the last 1, 7 and 30 days) are added together.
"""
import json

import joblib
import numpy as np
import pandas as pd
import shap

from . import config as c
from .daily_model import build_features
from .long_range import HORIZONS, WeatherWindows, build_state, conditional_input

DAILY_GROUPS = {
    "Current level": ["level"],
    "Recent changes": ["change_"],
    "Rain so far": ["rain_"],
    "Snow so far": ["snow_"],
    "Evaporation, temperature": ["et0_", "temp_"],
    "Season": ["season_"],
}
LONG_RANGE_GROUPS = {
    "Current level": ["level"],
    "Recent changes": ["change"],
    "Rain so far": ["rain"],
    "Future rain": ["future_rain"],
    "Future evaporation": ["future_et0"],
    "Season": ["sin", "cos"],
    "Days ahead": ["horizon"],
}


def contributions(model, x, groups):
    """SHAP values summed per group; rows are forecasts."""
    explainer = shap.TreeExplainer(model)
    values = pd.DataFrame(explainer.shap_values(x), x.index, x.columns)
    group = {col: name for name, starts in groups.items() for col in x if col.startswith(tuple(starts))}
    if set(group) != set(x.columns):
        raise ValueError(f"Inputs without a group: {set(x.columns) - set(group)}")
    base = float(np.ravel(explainer.expected_value)[0])
    if not np.allclose(values.sum(axis=1) + base, model.predict(x), atol=1e-3):
        raise ValueError("The contributions do not add up to the forecast")
    return values.T.groupby(group).sum().T, base


def main():
    daily = c.read_daily()
    package, long_range = joblib.load(c.MODELS / "daily.joblib"), joblib.load(c.MODELS / "long_range.joblib")
    test = slice("2019", c.LAST_IBB_DAY)
    x = build_features(daily, **package["feature_options"])[package["columns"]]
    values, _ = contributions(package["model"], x.loc[test].dropna(), DAILY_GROUPS)

    state, weather = build_state(daily).loc[test], WeatherWindows(daily)
    inputs = pd.concat([conditional_input(state, h, *weather.window(state.index, h)) for h in HORIZONS]).dropna()
    long_values, _ = contributions(long_range["conditional"], inputs, LONG_RANGE_GROUPS)

    # The largest miss of 2026, taken apart.
    change = daily["occupancy_total"].diff()
    recent = x.loc[c.FIRST_2026_DAY:][lambda d: d[["change_1", "rain_sum90"]].notna().all(axis=1)]
    recent = recent[change.reindex(recent.index).notna()]
    error = (change[recent.index] - package["model"].predict(recent)).abs()
    day = error.idxmax()
    parts, base = contributions(package["model"], recent.loc[[day]], DAILY_GROUPS)
    report = {
        "daily": {"importance": values.abs().mean().round(3).to_dict()},
        "long_range": {"importance": long_values.abs().mean().round(3).to_dict()},
        "largest_miss_since_2026": {
            "date": str(day.date()), "actual_change": round(float(change[day]), 2),
            "forecast_change": round(float(parts.iloc[0].sum() + base), 2), "base": round(base, 2),
            "rain_day_before_mm": round(float(daily["precip_mm"].shift(1)[day]), 1),
            "rain_same_day_mm": round(float(daily["precip_mm"][day]), 1),
            "contributions": parts.iloc[0].round(2).to_dict()},
    }
    (c.REPORTS / "explanations.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))
