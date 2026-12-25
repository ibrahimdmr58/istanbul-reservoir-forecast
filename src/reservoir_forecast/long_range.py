"""Forecast the total occupancy 30, 60 and 90 days ahead.

Two approaches are compared:
- Direct: predict the change over h days from today's state.
- Conditional: learn "what happens if this much rain falls in the next h days?". To forecast, the
  weather of each past year is tried in turn; the median is the forecast, the spread the interval.
  Scenarios use the water balance model, which behaves better in droughts (water_balance.py).

Against leakage: forecasts for year Y come from models trained on examples whose target day was
before year Y, and use only weather from before year Y.
"""
import json

import joblib
import lightgbm as lgb
import numpy as np
import pandas as pd
from sklearn.linear_model import RidgeCV
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from . import config as c
from .water_balance import WaterBalance

HORIZONS = (30, 60, 90)
STEPS = tuple(range(10, 91, 10))  # horizons the conditional model learns
SELECTION_YEARS = range(2010, 2019)
TEST_YEARS = range(2019, 2025)
FIRST_WEATHER_YEAR = 2001
NEAR_DAYS = 6  # live, a weather forecast replaces past years for the first days
TARGET_COVERAGE = 0.8


# ------------------------------------------------------------------- features

def build_state(g):
    """What is known on the evening of each day (rows are the day the forecast is made)."""
    # Short measurement gaps carry the last known value forward; nothing looks ahead.
    known = g["occupancy_total"].ffill(limit=5)
    x = pd.DataFrame(index=g.index)
    x["level"] = g["occupancy_total"]
    for n in (7, 30, 90):
        x[f"change{n}"] = known - known.shift(n)
    for n in (7, 30, 90, 180):
        x[f"rain{n}"] = g["precip_mm"].rolling(n).sum()
    x["et30"] = g["et0_mm"].rolling(30).sum()
    x["temp30"] = g["temp_mean_c"].rolling(30).mean()
    angle = 2 * np.pi * g.index.day_of_year / 365.25
    for k in (1, 2):
        x[f"sin{k}"], x[f"cos{k}"] = np.sin(k * angle), np.cos(k * angle)
    return x


def with_interactions(x):
    """For the linear model: let the effect of the level depend on the season."""
    x = x.copy()
    for s in ("sin1", "cos1"):
        x[f"level_{s}"] = x["level"] * x[s]
        x[f"rain30_{s}"] = x["rain30"] * x[s]
    return x


def day_number(dates):
    return np.minimum(dates.day_of_year.to_numpy(), 365)


def seasonal_mean(series, window=15):
    """Smoothed mean for each day of the year (1-365)."""
    s = series.dropna()
    mean = s.groupby(day_number(s.index)).mean().reindex(range(1, 366)).interpolate(limit_direction="both")
    three = pd.concat([mean, mean, mean], ignore_index=True)
    return three.rolling(window, center=True).mean().iloc[365:730].to_numpy()


# ---------------------------------------------------------- conditional model

CONDITIONAL_COLUMNS = ["level", "change30", "rain30", "rain90", "horizon",
                       "future_rain", "future_et0", "sin1", "cos1", "sin_target", "cos_target"]
# More rain never lowers the occupancy, more evaporation never raises it.
DIRECTIONS = [0, 0, 1, 1, 0, 1, -1, 0, 0, 0, 0]


def conditional_input(x, h, rain, et0):
    q = x[["level", "change30", "rain30", "rain90", "sin1", "cos1"]].copy()
    angle = 2 * np.pi * (x.index + pd.Timedelta(days=h)).day_of_year / 365.25
    q["sin_target"], q["cos_target"] = np.sin(angle), np.cos(angle)
    q["horizon"], q["future_rain"], q["future_et0"] = h, rain, et0
    return q[CONDITIONAL_COLUMNS]


class WeatherWindows:
    """Fast totals of rain and evaporation between two dates."""

    def __init__(self, g):
        self.cumulative = g[["precip_mm", "et0_mm"]].dropna().cumsum()

    def window(self, starts, h):
        """Totals over (start, start + h]; NaN if any end is missing."""
        first = self.cumulative.reindex(starts).to_numpy()
        last = self.cumulative.reindex(starts + pd.Timedelta(days=h)).to_numpy()
        return (last - first).T

    def window_in_year(self, days, h, year, skip=0):
        """The same calendar window in the given year, without its first `skip` days."""
        moved = [pd.Timestamp(year, t.month, 28 if (t.month, t.day) == (2, 29) else t.day) for t in days]
        return self.window(pd.DatetimeIndex(moved) + pd.Timedelta(days=skip), h - skip)


def conditional_examples(x, g, weather, cutoff, stride=2):
    """All (day, horizon) pairs whose target day is before `cutoff`."""
    inputs, targets = [], []
    for h in STEPS:
        y = g["occupancy_total"].shift(-h) - g["occupancy_total"]
        q = conditional_input(x, h, *weather.window(x.index, h))
        keep = (x.index + pd.Timedelta(days=h) < cutoff) & y.notna() & q.notna().all(axis=1)
        inputs.append(q[keep].iloc[::stride])
        targets.append(y[keep].iloc[::stride])
    return pd.concat(inputs), pd.concat(targets)


def fit_conditional(q, y):
    # LightGBM does not support monotone constraints with an L1 loss, hence the squared error.
    return lgb.LGBMRegressor(
        objective="l2", n_estimators=400, learning_rate=0.05, num_leaves=15,
        min_child_samples=150, subsample=0.7, subsample_freq=1, colsample_bytree=0.8,
        reg_lambda=5, monotone_constraints=DIRECTIONS, random_state=0, verbose=-1).fit(q, y)


def ensemble(model, x, h, weather, years, near=None):
    """Occupancy h days ahead under each past year's weather; rows are days, columns years.

    `near` holds the forecast (rain, evaporation) totals of the first NEAR_DAYS days, if known.
    """
    members = {}
    for year in years:
        rain, et0 = weather.window_in_year(x.index, h, year, 0 if near is None else NEAR_DAYS)
        if near is not None:
            rain, et0 = rain + near[0], et0 + near[1]
        if np.isnan(rain).any():
            continue
        members[year] = np.clip(
            x["level"].to_numpy() + model.predict(conditional_input(x, h, rain, et0)), 0, 100)
    return pd.DataFrame(members, index=x.index)


# --------------------------------------------------------------- direct models

def make_ridge():
    return make_pipeline(StandardScaler(), RidgeCV(np.logspace(0, 5, 16)))


def make_trees():
    return lgb.LGBMRegressor(
        objective="l1", n_estimators=250, learning_rate=0.04, num_leaves=8,
        min_child_samples=100, subsample=0.7, subsample_freq=1, colsample_bytree=0.7,
        reg_lambda=10, random_state=0, verbose=-1)


# ------------------------------------------------------------------ evaluation

BASELINES = ["unchanged", "seasonal_mean", "seasonal_change"]
CANDIDATES = ["ridge", "trees", "conditional", "blend"]
# These know the weather that actually came: not forecasts, but the error left in the scenarios.
KNOWN_WEATHER = ["conditional_known_weather", "scenario_model"]


def forecast_year(g, x, weather, year):
    """Forecasts of every method for every day of one year."""
    cutoff = pd.Timestamp(year, 1, 1)
    level = g["occupancy_total"]
    examples = conditional_examples(x, g, weather, cutoff)
    conditional = fit_conditional(*examples)
    balance = WaterBalance(DIRECTIONS).fit(*examples)
    parts = []
    for h in HORIZONS:
        target = level.shift(-h)
        change = target - level
        complete = x.notna().all(axis=1)
        train = (x.index + pd.Timedelta(days=h) < cutoff) & change.notna() & complete
        test = (x.index.year == year) & target.notna() & complete
        if not test.any():
            continue
        xt, s = x[test], level[test]
        mean_level = seasonal_mean(level[level.index < cutoff])
        mean_change = seasonal_mean(change[train])
        t = pd.DataFrame({"year": year, "horizon": h, "level": s, "actual": target[test]})
        t["unchanged"] = s
        t["seasonal_mean"] = mean_level[day_number(xt.index + pd.Timedelta(days=h)) - 1]
        t["seasonal_change"] = s + mean_change[day_number(xt.index) - 1]
        t["ridge"] = s + make_ridge().fit(with_interactions(x[train]), change[train]).predict(with_interactions(xt))
        t["trees"] = s + make_trees().fit(x[train], change[train]).predict(xt)
        members = ensemble(conditional, xt, h, weather, range(FIRST_WEATHER_YEAR, year))
        t["conditional"] = members.median(axis=1)
        t["conditional_low"] = members.quantile(0.1, axis=1)
        t["conditional_high"] = members.quantile(0.9, axis=1)
        t["blend"] = t[["ridge", "trees", "conditional"]].mean(axis=1)
        known = conditional_input(xt, h, *weather.window(xt.index, h))
        t["conditional_known_weather"] = (s + conditional.predict(known)).clip(0, 100)
        t["scenario_model"] = (s + balance.predict(known)).clip(0, 100)
        parts.append(t)
    return pd.concat(parts)


def live_forecast(package, x, weather, h, near=None):
    """Forecast h days after the given days; the interval is calibrated on past errors.

    Each day uses the weather of the years before its own.
    """
    if package["selected"] != "conditional":
        raise NotImplementedError("Live use is only implemented for the conditional model")
    complete = x[[col for col in CONDITIONAL_COLUMNS if col in x]].notna().all(axis=1)
    if near is not None:
        complete &= ~np.isnan(near).any(axis=0)
        near = near[:, complete]
    x = x[complete]
    parts = []
    for year in x.index.year.unique():
        rows = x.index.year == year
        parts.append(ensemble(package["conditional"], x[rows], h, weather, range(FIRST_WEATHER_YEAR, year),
                              None if near is None else near[:, rows]))
    members = pd.concat(parts)
    margin = np.interp(h, [0, *HORIZONS], [0, *(package["margin"][u] for u in HORIZONS)])
    return pd.DataFrame({
        "forecast": members.median(axis=1),
        "low": (members.quantile(0.1, axis=1) - margin).clip(0, 100),
        "high": (members.quantile(0.9, axis=1) + margin).clip(0, 100),
    })


def test_since_2026(package, full, weather):
    """From April 2026 on: never seen by the model, and measured by another source."""
    x = build_state(full).loc[c.FIRST_2026_DAY:]
    level = full["occupancy_total"]
    past = level[:c.LAST_IBB_DAY]
    result = {}
    for h in HORIZONS:
        t = live_forecast(package, x, weather, h)
        t["actual"] = level.shift(-h)
        t["unchanged"] = level
        t["seasonal_change"] = level + seasonal_mean(past.shift(-h) - past)[day_number(level.index) - 1]
        q = conditional_input(x.loc[t.index], h, *weather.window(t.index, h))
        full_rows = q.notna().all(axis=1)
        t.loc[full_rows, "scenario_model"] = (
            t["unchanged"][full_rows] + package["balance"].predict(q[full_rows])).clip(0, 100)
        t = t.dropna()
        errors = t[["unchanged", "seasonal_change", "forecast", "scenario_model"]].sub(t["actual"], axis=0)
        result[h] = {"days": len(t), **errors.abs().mean().round(2).to_dict(),
                     "bias": round(float(errors["forecast"].mean()), 2),
                     "coverage_pct": round(float(t["actual"].between(t["low"], t["high"]).mean() * 100), 1)}
    return result


def mae_table(t, columns):
    return t.groupby("horizon")[columns].apply(
        lambda d: d.sub(t.loc[t["horizon"] == d.name, "actual"], axis=0).abs().mean())


def interval_margins(t, model):
    """Widen the conditional spread according to the actual errors of past years, per horizon."""
    margins = {}
    for h, d in t.groupby("horizon"):
        shift = d[model] - d["conditional"]
        overshoot = np.maximum(d["conditional_low"] + shift - d["actual"],
                               d["actual"] - d["conditional_high"] - shift)
        margins[h] = max(0.0, float(overshoot.quantile(TARGET_COVERAGE)))
    return margins


def add_interval(t, model, margins):
    m, shift = t["horizon"].map(margins), t[model] - t["conditional"]
    return t.assign(forecast=t[model].clip(0, 100),
                    low=(t["conditional_low"] + shift - m).clip(0, 100),
                    high=(t["conditional_high"] + shift + m).clip(0, 100))


def main():
    full = c.read_daily()
    g = full.loc[:c.LAST_IBB_DAY]
    x, weather = build_state(g), WeatherWindows(full)

    t = pd.concat([forecast_year(g, x, weather, year) for year in [*SELECTION_YEARS, *TEST_YEARS]])
    selection, test = t[t["year"].isin(SELECTION_YEARS)], t[t["year"].isin(TEST_YEARS)]
    methods = BASELINES + CANDIDATES + KNOWN_WEATHER
    selection_mae = mae_table(selection, methods)
    best = selection_mae[CANDIDATES].mean().idxmin()
    print(f"SELECTION 2010-2018, MAE\n{selection_mae.round(2).T}\nselected: {best}")

    margins = interval_margins(selection, best)
    test = add_interval(test, best, margins)
    test_mae = mae_table(test, methods)
    print(f"\nTEST 2019 - February 2024, MAE\n{test_mae.round(2).T}")
    by_horizon = test.groupby("horizon")
    coverage = test["actual"].between(test["low"], test["high"]).groupby(test["horizon"]).mean() * 100
    error = test["forecast"] - test["actual"]
    yearly = {f"{h}_{year}": mae_table(d, [*BASELINES, best]).loc[h].round(1).to_dict()
              for (h, year), d in test.groupby(["horizon", "year"])}

    # The live models are trained on all IBB data.
    examples = conditional_examples(x, g, weather, c.LAST_IBB_DAY + pd.Timedelta(days=1))
    package = {"selected": best, "margin": margins, "trained_until": str(c.LAST_IBB_DAY.date()),
               "conditional": fit_conditional(*examples), "balance": WaterBalance(DIRECTIONS).fit(*examples)}
    c.MODELS.mkdir(exist_ok=True)
    joblib.dump(package, c.MODELS / "long_range.joblib", compress=3)
    new = test_since_2026(package, full, weather)
    print(f"\nSINCE APRIL 2026\n{pd.DataFrame(new)}")

    report = {
        "selected_model": best,
        "selection_2010_2018": selection_mae.round(2).to_dict("index"),
        "test_2019_2024": test_mae.round(2).to_dict("index"),
        "test_days": by_horizon.size().to_dict(),
        # Forecasting too much water is the dangerous mistake, so its share is reported separately.
        "test_bias": error.groupby(test["horizon"]).mean().round(2).to_dict(),
        "test_too_high_pct": ((error > 0).groupby(test["horizon"]).mean() * 100).round(1).to_dict(),
        "since_2026": new,
        "interval": {"target_pct": 80, "coverage_pct": coverage.round(1).to_dict(),
                     "mean_width": (test["high"] - test["low"]).groupby(test["horizon"]).mean().round(1).to_dict(),
                     "margin": margins},
        "by_year": yearly,
    }
    c.REPORTS.mkdir(exist_ok=True)
    (c.REPORTS / "long_range.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    pd.concat([selection, test]).round(3).to_csv(c.REPORTS / "long_range_forecasts.csv", index_label="date")
