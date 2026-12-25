"""Retrain the models used by the page on every measurement so far.

The models in daily.joblib and dams.joblib stop at February 2024, which keeps all later
measurements for testing. The page uses the models written here, which also learn from the
measurements since 2026. Before that, a retrained model has to prove itself: trained without the
last 30 measured days, it may not be clearly worse on those days than the fixed model. If it is,
the page keeps the fixed model.

The long-range model is not retrained: adding 2026 did not lower its error. It does use the weather
of every completed year.
"""
import json

import joblib
import numpy as np
import pandas as pd

from . import config as c
from .daily_model import build_features, make_trees, quantile_models
from .dam_model import all_dams, make_model

CHECK_DAYS = 30
MAX_ERROR_RATIO = 1.1
REPORT_MONTHS = 12


def usable_rows(x, y):
    """Rows for training: complete ones from IBB; later ones may lack some of the older changes."""
    date = x.index.get_level_values("date")
    complete = x.notna().all(axis=1)
    enough = x[["change_1", "rain_sum90"]].notna().all(axis=1)
    return y.notna() & (((date <= c.LAST_IBB_DAY) & complete) | ((date >= c.FIRST_2026_DAY) & enough))


def compare(make, fixed, x, y, start, end):
    """Absolute errors in [start, end) of the fixed model and of one retrained on the days before."""
    date, rows = x.index.get_level_values("date"), usable_rows(x, y)
    train, test = rows & (date < start), rows & (date >= start) & (date < end)
    if not test.any():
        return pd.DataFrame(columns=["fixed", "retrained"], dtype=float)
    forecasts = {"fixed": fixed.predict(x[test]), "retrained": make().fit(x[train], y[train]).predict(x[test])}
    return pd.DataFrame({name: (f - y[test]).abs() for name, f in forecasts.items()})


def is_good_enough(errors):
    return bool(errors["retrained"].mean() <= MAX_ERROR_RATIO * errors["fixed"].mean())


def retrain(make, fixed, x, y):
    """The report of one model, and the rows to train on (None if it failed the check)."""
    rows = usable_rows(x, y)
    date = x.index.get_level_values("date")
    days = date[rows & (date >= c.FIRST_2026_DAY)].unique().sort_values()
    end = days[-1] + pd.Timedelta(days=1)
    # What retraining on the first day of each month would have given; the first two months only train.
    months = pd.period_range(days[0], days[-1], freq="M")[2:][-REPORT_MONTHS:]
    periods = [(m.start_time, (m + 1).start_time) for m in months] + [(days[-CHECK_DAYS], end)]
    *monthly, last = joblib.Parallel(4)(joblib.delayed(compare)(make, fixed, x, y, *p) for p in periods)

    def summary(errors):
        return {"forecasts": len(errors), **errors.mean().round(4).to_dict()}

    passed = is_good_enough(last)
    report = {"retrained_monthly": summary(pd.concat(monthly)), "last_30_days": summary(last),
              "used": "retrained" if passed else "fixed", "days_since_2026": len(days),
              "trained_until": str((days[-1] if passed else c.LAST_IBB_DAY).date())}
    return report, rows if passed else None


def main():
    daily = c.read_daily()
    fixed, dams = joblib.load(c.MODELS / "daily.joblib"), joblib.load(c.MODELS / "dams.joblib")
    x = build_features(daily, **fixed["feature_options"])[fixed["columns"]]
    y = daily["occupancy_total"].diff()
    x_dams, y_dams = all_dams(daily)

    report = {}
    report["daily"], rows = retrain(make_trees, fixed["model"], x, y)
    if rows is not None:
        low, high = (m.fit(x[rows], y[rows]) for m in quantile_models())
        fixed |= {"model": make_trees().fit(x[rows], y[rows]), "low": low, "high": high}
    report["dams"], rows = retrain(make_model, dams["model"], x_dams, y_dams)
    if rows is not None:
        dams |= {"model": make_model().fit(x_dams[rows], y_dams[rows])}

    for name, package in (("daily", fixed), ("dams", dams)):
        package["trained_until"] = report[name]["trained_until"]
        if not np.isfinite(package["model"].predict(x if name == "daily" else x_dams)).all():
            raise ValueError(f"The {name} model gives invalid forecasts")
        joblib.dump(package, c.MODELS / f"{name}_live.joblib", compress=3)
    (c.REPORTS / "live_models.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))
