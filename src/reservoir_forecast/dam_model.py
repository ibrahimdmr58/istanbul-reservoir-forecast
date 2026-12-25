"""Forecast tomorrow's occupancy of each reservoir.

One model is trained on all ten reservoirs together: the inputs are those of the daily model, but
with the reservoir's own level and the rain at the nearest weather point. Its capacity tells the
reservoirs apart. Separate models are compared on the selection years as well; they are about as
accurate, but ten models would make the web page several times larger.
"""
import json

import joblib
import pandas as pd

from . import config as c
from .daily_model import SELECTION_YEARS, TEST_YEARS, build_features, make_trees


def dam_features(daily, dam):
    """The features of the daily model, seen from one reservoir."""
    own = daily.assign(occupancy_total=daily[f"occupancy_{dam}"], precip_mm=daily[f"precip_{c.DAM_POINTS[dam]}_mm"])
    return build_features(own).assign(capacity=c.CAPACITY_M3[dam] / 1e6)


def make_model():
    return make_trees(max_iter=500)


def all_dams(daily):
    """Inputs, one-day changes and levels of the day before; rows are (dam, date)."""
    x = pd.concat({dam: dam_features(daily, dam) for dam in c.DAMS}, names=["dam", "date"])
    y = pd.concat({dam: daily[f"occupancy_{dam}"].diff() for dam in c.DAMS}, names=["dam", "date"])
    return x, y


def forecast_year(x, y, year, separate):
    """Changes in one year, forecast by models trained only on earlier years."""
    years = x.index.get_level_values("date").year
    usable = y.notna() & x.notna().all(axis=1)
    train, test = usable & (years < year), usable & (years == year)
    if not separate:
        return pd.Series(make_model().fit(x[train], y[train]).predict(x[test]), x.index[test])
    dam = x.index.get_level_values("dam")
    return pd.concat([
        pd.Series(make_trees().fit(x[train & own], y[train & own]).predict(x[test & own]), x.index[test & own])
        for own in (dam == name for name in c.DAMS)])


def score(forecast, y):
    """Mean absolute error of each dam, and of the city total built from the ten forecasts."""
    t = pd.DataFrame({"actual": y, "model": forecast}).dropna()
    errors = pd.DataFrame({"model": (t["actual"] - t["model"]).abs(), "unchanged": t["actual"].abs()})
    result = errors.groupby("dam").mean().round(3).loc[c.DAMS].to_dict("index")
    capacity = pd.Series(c.CAPACITY_M3)
    total = [t[col].unstack("dam").dropna().mul(capacity).sum(axis=1) / capacity.sum() for col in ("actual", "model")]
    return result | {"total_from_dams": {"model": round(float((total[0] - total[1]).abs().mean()), 3),
                                         "unchanged": round(float(total[0].abs().mean()), 3), "days": len(total[0])}}


def main():
    daily = c.read_daily()
    x, y = all_dams(daily)
    past = x.index.get_level_values("date") <= c.LAST_IBB_DAY
    x_past, y_past = x[past], y[past]

    jobs = [("separate", year) for year in SELECTION_YEARS] + [
        ("pooled", year) for year in [*SELECTION_YEARS, *TEST_YEARS]]
    parts = joblib.Parallel(4)(joblib.delayed(forecast_year)(x_past, y_past, year, kind == "separate")
                               for kind, year in jobs)

    def period(kind, years):
        return pd.concat([p for (k, year), p in zip(jobs, parts, strict=True) if k == kind and year in years])

    # This model never sees 2026, so it can be tested there. live_models.py trains the one on the page.
    train = y_past.notna() & x_past.notna().all(axis=1)
    model = make_model().fit(x_past[train], y_past[train])
    recent = ~past & y.notna() & x[["change_1", "rain_sum90"]].notna().all(axis=1)
    report = {
        "selection_2014_2018": {kind: score(period(kind, SELECTION_YEARS), y) for kind in ("separate", "pooled")},
        "test_2019_2024": score(period("pooled", TEST_YEARS), y),
        "since_2026": score(pd.Series(model.predict(x[recent]), x.index[recent]), y),
    }
    joblib.dump({"model": model, "columns": list(x.columns), "trained_until": str(c.LAST_IBB_DAY.date())},
                c.MODELS / "dams.joblib", compress=3)
    (c.REPORTS / "dam_model.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(pd.concat({name: pd.DataFrame(report[name]).T for name in ("test_2019_2024", "since_2026")}, axis=1))
