"""Test the models on the DSI series, which was never used for training (May 2024 - Dec 2025).

The DSI series is on average 0.2 points below the ISKI value and lacks January-April and most
weekends. It is therefore used only for testing.
"""
import json

import joblib
import pandas as pd

from . import config as c
from .chain import forecast_chain
from .long_range import HORIZONS, WeatherWindows, build_state, live_forecast


def read_series(name):
    data = json.loads((c.RAW / c.FILE_OCCUPANCY_HISTORY).read_text(encoding="utf-8"))[name]
    return pd.Series({pd.Timestamp(d["date"]): d["fill_rate"] for d in data}, dtype=float).dropna()


def _mae(a, b):
    return float((a - b).abs().mean())


def main():
    iski, dsi = read_series("data"), read_series("dsi_official")
    gap = (iski - dsi).dropna()
    report = {"common_days": len(gap), "iski_minus_dsi": round(float(gap.mean()), 2),
              "gap_std": round(float(gap.std()), 2)}

    daily = c.read_daily()
    g = daily.assign(occupancy_total=dsi[:"2025-12-31"].reindex(daily.index))
    y = g["occupancy_total"]

    p = joblib.load(c.MODELS / "daily.joblib")
    recent = g.loc["2024-01-01":"2025-12-31"]
    chain = forecast_chain([p["model"], p["low"], p["high"]], recent, recent.index, p["margin"], steps=3)
    spacing = y.dropna().index.to_series().diff().dt.days
    for k in (1, 3):  # 3: from Friday to Monday
        d = chain[k].assign(actual=y, last=y.shift(k)).dropna()
        d = d[spacing.reindex(d.index) == k]
        report[f"{k}_day"] = {"days": len(d), "model": round(_mae(d.actual, d.forecast), 3),
                              "unchanged": round(_mae(d.actual, d["last"]), 3)}

    package, weather = joblib.load(c.MODELS / "long_range.joblib"), WeatherWindows(daily)
    x = build_state(g).loc["2024-06":"2025-12"]
    for h in HORIZONS:
        t = live_forecast(package, x, weather, h).assign(actual=y.shift(-h), now=y).dropna()
        report[f"{h}_day"] = {"days": len(t), "model": round(_mae(t.actual, t.forecast), 2),
                              "unchanged": round(_mae(t.actual, t.now), 2),
                              "coverage_pct": round(float(t.actual.between(t.low, t.high).mean() * 100), 1)}
    (c.REPORTS / "dsi_test.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(pd.DataFrame({k: v for k, v in report.items() if isinstance(v, dict)}).T)
