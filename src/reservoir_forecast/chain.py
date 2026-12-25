"""Step day by day from the last measurement to today or tomorrow.

About a quarter of the days are missing at the live source. If the last measurement is two days
old, yesterday is forecast first and that value becomes an input for today's forecast.
This module also measures the error per number of steps and calibrates the intervals.
"""
import json

import joblib
import numpy as np
import pandas as pd

from . import config as c
from .daily_model import SELECTION_YEARS, TEST_YEARS, build_features, make_trees, quantile_models

MAX_STEPS = 7
MAX_GAP = 20  # days; longer measurement gaps are not filled


def fill_gaps(s):
    """Fill short gaps linearly between the measurements on both sides."""
    day = pd.Series(np.arange(len(s), dtype=float), s.index).where(s.notna())
    return s.interpolate(limit_area="inside").where(day.bfill() - day.ffill() <= MAX_GAP)


def forecast_chain(models, table, days, margin, steps=MAX_STEPS):
    """Forecast each target day from the measurement k days earlier (k = 1..steps).

    Returns {k: DataFrame(forecast, below, above)}; below and above are the summed widths of the
    daily intervals. Rows are empty when there is no measurement k days earlier.
    """
    measured = table["occupancy_total"]
    filled = fill_gaps(measured)
    base = build_features(table.assign(occupancy_total=filled))
    forecast, result = {}, {}
    for k in range(1, steps + 1):
        # level[j]: occupancy j days before the target; after the measurement these are forecasts.
        level = {j: (forecast[k - j] if j < k else filled).shift(j) for j in range(1, 9)}
        x = base.copy()
        x["level"] = level[1]
        for j in range(1, 8):
            x[f"change_{j}"] = level[j] - level[j + 1]
        x["change_mean7"] = (level[1] - level[8]) / 7
        q = x[x.notna().all(axis=1) & measured.shift(k).notna()]
        middle, low, high = (m.predict(q) for m in models)
        previous = result.get(k - 1)
        below, above = (0, 0) if previous is None else (
            previous[side].shift(1).reindex(q.index) for side in ("below", "above"))
        forecast[k] = (q["level"] + middle).clip(0, 100).reindex(table.index)
        result[k] = pd.DataFrame({
            "forecast": forecast[k][q.index],
            "below": np.maximum(middle - low + margin, 0) + below,
            "above": np.maximum(high + margin - middle, 0) + above}).reindex(table.index)
    return {k: r[r.index.isin(days)] for k, r in result.items()}


def _with_actual(chain, level):
    return pd.concat({k: d.assign(actual=level, last=level.shift(k)) for k, d in chain.items()},
                     names=["steps"]).dropna()


def _one_year(year, table, margin):
    x, y = build_features(table), table["occupancy_total"].diff()
    train = (x.index.year < year) & y.notna() & x.notna().all(axis=1)
    models = [m.fit(x[train], y[train]) for m in (make_trees(), *quantile_models())]
    chain = forecast_chain(models, table, table.index[table.index.year == year], margin)
    return _with_actual(chain, table["occupancy_total"])


def score(d, scale):
    s = d.index.get_level_values("steps").map(scale).to_numpy()
    inside = d["actual"].between(d["forecast"] - s * d["below"], d["forecast"] + s * d["above"])
    return pd.DataFrame({
        "days": d.groupby("steps").size(),
        "mae": (d["actual"] - d["forecast"]).abs().groupby("steps").mean().round(3),
        "unchanged": (d["actual"] - d["last"]).abs().groupby("steps").mean().round(3),
        "coverage_pct": (inside.groupby("steps").mean() * 100).round(1)})


def main():
    daily = c.read_daily()
    package = joblib.load(c.MODELS / "daily.joblib")
    margin = package["margin"]
    past = daily.loc[:c.LAST_IBB_DAY]
    t = pd.concat(joblib.Parallel(4)(
        joblib.delayed(_one_year)(year, past, margin) for year in [*SELECTION_YEARS, *TEST_YEARS]))
    year = t.index.get_level_values("date").year
    selection, test = t[year.isin(SELECTION_YEARS)], t[year.isin(TEST_YEARS)]

    # The scale makes the interval cover 80% of the selection years. One step is already calibrated.
    ratio = np.maximum((selection["forecast"] - selection["actual"]) / selection["below"].clip(lower=1e-6),
                       (selection["actual"] - selection["forecast"]) / selection["above"].clip(lower=1e-6))
    scale = ratio.groupby("steps").quantile(0.8).round(3).to_dict() | {1: 1.0}

    # 2026: start from the previous available measurement, as happens live.
    models = [package[k] for k in ("model", "low", "high")]
    chain = forecast_chain(models, daily, daily.loc[c.FIRST_2026_DAY:].index, margin)
    new = _with_actual(chain, daily["occupancy_total"])
    measured_days = daily["occupancy_total"].dropna().index.to_series()
    gap = (measured_days - measured_days.shift(1)).dt.days
    new = new[[gap.get(day) == k for k, day in new.index]]

    report = {"scale": scale}
    for name, d in (("selection_2014_2018", selection), ("test_2019_2024", test), ("since_2026", new)):
        s = score(d, scale)
        report[name] = s.to_dict("index")
        print(f"{name}\n{s}")
    (c.REPORTS / "chain.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
