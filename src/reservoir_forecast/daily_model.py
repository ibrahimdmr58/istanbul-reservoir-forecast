"""Forecast tomorrow's total occupancy.

The target is the one-day change, not the level. Every input is known the day before the target
day, and only data that is also available live is used (occupancy, weather, calendar).
"""
import json

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import RidgeCV
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from . import config as c

SELECTION_YEARS = range(2014, 2019)  # settings are chosen here
TEST_YEARS = range(2019, 2025)       # never used for selection
QUANTILES = (0.1, 0.9)               # 80% interval
SCALE_DAYS, SCALE_MIN_DAYS = 60, 15  # days used to adjust the width of the interval


def build_features(daily, by_point=False, target_day_rain=False):
    """Rows are labelled by target day; columns hold information up to the day before."""
    level = daily["occupancy_total"]
    change = level.diff()
    rain = daily["precip_mm"]
    x = pd.DataFrame(index=daily.index)
    x["level"] = level.shift(1)
    for k in range(1, 8):
        x[f"change_{k}"] = change.shift(k)
    x["change_mean7"] = change.shift(1).rolling(7, min_periods=4).mean()
    for k in range(1, 6):
        x[f"rain_{k}"] = rain.shift(k)
    for n in (7, 14, 30, 90):
        x[f"rain_sum{n}"] = rain.shift(1).rolling(n).sum()
    x["snow_sum7"] = daily["snow_cm"].shift(1).rolling(7).sum()
    x["et0_1"] = daily["et0_mm"].shift(1)
    x["temp_1"] = daily["temp_mean_c"].shift(1)
    angle = 2 * np.pi * daily.index.day_of_year / 365.25
    x["season_sin"], x["season_cos"] = np.sin(angle), np.cos(angle)
    if by_point:
        for point in c.WEATHER_POINTS:
            for k in (1, 2):
                x[f"rain_{point}_{k}"] = daily[f"precip_{point}_mm"].shift(k)
    if target_day_rain:
        x["rain_target_day"] = rain
    return x


def make_trees(loss="absolute_error", **params):
    params = {"max_iter": 300, "learning_rate": 0.04, "random_state": 0} | params
    return HistGradientBoostingRegressor(loss=loss, **params)


def quantile_models():
    return [make_trees("quantile", quantile=q, max_iter=200) for q in QUANTILES]


CANDIDATES = {
    "ridge": (lambda: make_pipeline(StandardScaler(), RidgeCV(np.logspace(-2, 4, 13))), {}),
    "trees": (make_trees, {}),
    "trees_small_leaves": (lambda: make_trees(max_iter=500, max_leaf_nodes=15, min_samples_leaf=30), {}),
    "trees_by_point": (make_trees, {"by_point": True}),
}
# What if tomorrow's rain were known exactly? For information only, never selected.
UPPER_BOUND = {"trees_target_day_rain": (make_trees, {"target_day_rain": True})}


def _fit_and_predict(make, x, y, train, test):
    return pd.Series(make().fit(x[train], y[train]).predict(x[test]), x.index[test])


def walk_forward(make, x, y, years):
    """Predict each year with a model trained only on earlier years."""
    usable = y.notna() & x.notna().all(axis=1)
    splits = [(usable & (x.index.year < year), usable & (x.index.year == year)) for year in years]
    return pd.concat(joblib.Parallel(4)(
        joblib.delayed(_fit_and_predict)(make, x, y, train, test) for train, test in splits if test.any()))


def scores(actual, predicted, rain):
    """Errors in percentage points. Direction is scored on changes larger than 0.02."""
    error = (actual - predicted).abs()
    clear = actual.abs() > 0.02
    rainy = rain.shift(1).reindex(actual.index) > 5  # mean of the points on the previous day
    return {
        "days": int(len(actual)),
        "mae": round(float(error.mean()), 3),
        "mae_rainy": round(float(error[rainy].mean()), 3),
        "error_p90": round(float(error.quantile(0.9)), 3),
        "direction_correct_pct": round(float((np.sign(predicted) == np.sign(actual))[clear].mean() * 100), 1),
    }


def rolling_scale(ratio):
    """Interval width for each day, learned from the last measured days before it.

    `ratio` is the error divided by the width of the interval on that side (above 1: outside).
    The scale is its 80% quantile, so the interval widens after bad weeks and narrows after good ones.
    The quantile is raised slightly, as usual in conformal prediction, because there are few days.
    """
    past = ratio.dropna()
    level = (QUANTILES[1] - QUANTILES[0]) * (1 + 1 / SCALE_DAYS)
    scale = past.rolling(SCALE_DAYS, min_periods=SCALE_MIN_DAYS).quantile(level, interpolation="higher")
    return scale.reindex(ratio.index).ffill().shift(1).fillna(1.0)


def error_ratio(actual, forecast, low, high):
    return np.maximum((forecast - actual) / (forecast - low).clip(lower=0.01),
                      (actual - forecast) / (high - forecast).clip(lower=0.01))


def main():
    daily = c.read_daily()
    y = daily["occupancy_total"].diff()
    rain = daily["precip_mm"]

    # 1) Choose a candidate on 2014-2018 only.
    selection = {}
    for name, (make, options) in (CANDIDATES | UPPER_BOUND).items():
        p = walk_forward(make, build_features(daily, **options), y, SELECTION_YEARS)
        selection[name] = scores(y[p.index], p, rain)
        print(f"selection  {name:24s} MAE {selection[name]['mae']:.3f}")
    best = min(CANDIDATES, key=lambda name: selection[name]["mae"])
    make, options = CANDIDATES[best]
    x = build_features(daily, **options)
    print("selected:", best)

    # 2) Interval: widened until it covers 80% of the selection years.
    make_quantiles = [lambda i=i: quantile_models()[i] for i in range(2)]
    low, high = (walk_forward(m, x, y, SELECTION_YEARS) for m in make_quantiles)
    overshoot = np.maximum(low - y[low.index], y[high.index] - high)
    margin = float(overshoot.quantile(QUANTILES[1] - QUANTILES[0]))

    # 3) Test: 2019 - February 2024.
    p = walk_forward(make, x, y, TEST_YEARS)
    test = pd.DataFrame({
        "actual": y, "model": p,
        "low": walk_forward(make_quantiles[0], x, y, TEST_YEARS) - margin,
        "high": walk_forward(make_quantiles[1], x, y, TEST_YEARS) + margin,
    }).loc[p.index]
    test["period"] = "test_2019_2024"

    # 4) 2026: another source, one decimal, with gaps.
    train = (y.index <= c.LAST_IBB_DAY) & y.notna() & x.notna().all(axis=1)
    model = make().fit(x[train], y[train])
    quantiles = [m.fit(x[train], y[train]) for m in quantile_models()]
    recent = ((y.index >= c.FIRST_2026_DAY) & y.notna()
              & x[["change_1", "rain_sum90"]].notna().all(axis=1))
    new = pd.DataFrame({
        "actual": y[recent], "model": model.predict(x[recent]),
        "low": quantiles[0].predict(x[recent]) - margin,
        "high": quantiles[1].predict(x[recent]) + margin,
        "period": "since_2026",
    })

    result = pd.concat([test, new])
    result["unchanged"] = 0.0
    result["same_change"] = y.shift(1)
    result["previous_level"] = daily["occupancy_total"].shift(1)

    report = {"selected_model": best, "selection_2014_2018": selection, "interval_margin": round(margin, 3)}
    for period, d in result.groupby("period"):
        d = d.dropna()
        report[period] = {m: scores(d["actual"], d[m], rain) for m in ("unchanged", "same_change", "model")}
        scale = rolling_scale(error_ratio(d["actual"], d["model"], d["low"], d["high"]))
        report[period]["interval"] = {"target_pct": 80}
        for name, s in (("fixed", 1.0), ("rolling", scale)):
            low, high = d["model"] - s * (d["model"] - d["low"]), d["model"] + s * (d["high"] - d["model"])
            report[period]["interval"][name] = {
                "coverage_pct": round(float(d["actual"].between(low, high).mean() * 100), 1),
                "mean_width": round(float((high - low).mean()), 3)}
        print(f"{period}: MAE {report[period]['model']['mae']} "
              f"(unchanged {report[period]['unchanged']['mae']}), "
              f"interval covers {report[period]['interval']['rolling']['coverage_pct']}%")

    c.REPORTS.mkdir(exist_ok=True)
    c.MODELS.mkdir(exist_ok=True)
    (c.REPORTS / "daily_model.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    result.round(4).to_csv(c.REPORTS / "daily_forecasts.csv", index_label="date")
    joblib.dump({"model": model, "low": quantiles[0], "high": quantiles[1], "margin": margin,
                 "feature_options": options, "columns": list(x.columns),
                 "trained_until": str(y.index[train].max().date())},
                c.MODELS / "daily.joblib", compress=3)
