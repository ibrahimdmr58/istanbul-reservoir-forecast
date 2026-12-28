"""Record today's measurement and forecasts in a log that is never rewritten.

A scheduled job runs this several times a day (.github/workflows/daily.yml); the page works without it.
The log proves that a forecast was made before the value was known:
- A recorded forecast is never changed.
- It is recorded before the target day's measurement is published (before 08:00).
- If the source has no value, the day stays empty; nothing is made up.
"""
import json
import os
from datetime import datetime, timedelta, timezone

import joblib
import pandas as pd
import requests

from . import config as c
from . import scenarios
from .clean import weather as archived_weather
from .daily_model import build_features, error_ratio, rolling_scale
from .download import get_json

TURKEY = timezone(timedelta(hours=3))
LOG = c.LIVE / "forecast_log.json"
SITE_DATA = c.DEMO / "data.js"
LAST_RECORDING_HOUR = 8  # ISKI publishes the measurement at about 09:00


# ------------------------------------------------------------ external sources

def latest_measurement():
    v = get_json(c.OCCUPANCY_API)
    time = datetime.fromisoformat(v["measuredAt"].replace("Z", "+00:00")).astimezone(TURKEY)
    value = float(v["fillRate"])
    if not 0 <= value <= 100:
        raise ValueError(f"Unexpected occupancy: {value}")
    return {"date": time.date().isoformat(), "value": value, "measured_at": time.isoformat()}


def measurement_history():
    data = get_json(c.OCCUPANCY_API + "/history", days="all")["data"]
    return {d["date"]: float(d["fill_rate"]) for d in data if d["fill_rate"] is not None}


def weather_model(columns, **model):
    """The last 92 days, today and the forecast for a week; mean of all points."""
    points = c.WEATHER_POINTS.values()
    data = get_json(
        c.OPEN_METEO_FORECAST,
        latitude=",".join(str(p[0]) for p in points),
        longitude=",".join(str(p[1]) for p in points),
        daily=",".join(columns),
        past_days=92, forecast_days=8, timezone="Europe/Istanbul", **model,
    )
    table = pd.concat([pd.DataFrame(p["daily"]) for p in data])
    table["time"] = pd.to_datetime(table["time"])
    table["precipitation_sum"] = table["precipitation_sum"].astype(float).clip(lower=0)  # ECMWF can give -0.2 mm
    return table.groupby("time")[list(columns)].mean().rename(columns=c.WEATHER_COLUMNS)


def live_weather():
    """Rain is the mean of two weather models; if the second one does not answer, the first is used alone."""
    table = weather_model(c.WEATHER_COLUMNS)
    try:
        second = weather_model(["precipitation_sum"], models=c.SECOND_WEATHER_MODEL)
    except (requests.RequestException, KeyError, TypeError) as error:
        print(f"the second weather model is not available: {type(error).__name__}")
        return table
    rain = pd.concat([table["precip_mm"], second["precip_mm"].reindex(table.index)], axis=1)
    return table.assign(precip_mm=rain.mean(axis=1))


def extend_weather(live):
    """Add the archived days before the live window (needed for 90-day totals)."""
    archive = archived_weather()[live.columns]
    return pd.concat([archive[archive.index < live.index.min()], live])


# ------------------------------------------------------------------------- log

def read_log():
    if LOG.exists():
        return json.loads(LOG.read_text(encoding="utf-8"))
    return {"measurements": {}, "forecasts": {}, "long_range": {}}


def write_safely(path, text):
    """Write to a temporary file first, so an interruption cannot damage the old one."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(text, encoding="utf-8")
    os.replace(temporary, path)


def add_measurement(log, m):
    """Update a day if a newer measurement arrives."""
    old = log["measurements"].get(m["date"])
    if old is None or m["measured_at"] >= old["measured_at"]:
        log["measurements"][m["date"]] = {"value": m["value"], "measured_at": m["measured_at"]}


def is_late(base_date, now):
    """No forecast is recorded once the next morning's measurement is close."""
    target = datetime.fromisoformat(base_date).date() + timedelta(days=1)
    return now >= datetime(target.year, target.month, target.day, LAST_RECORDING_HOUR, tzinfo=TURKEY)


def forecast_status(log, base_date, now):
    """Can a forecast for the next day be recorded? Returns (target, obstacle)."""
    target = (datetime.fromisoformat(base_date).date() + timedelta(days=1)).isoformat()
    if target in log["forecasts"]:
        return target, "a forecast for this day is already recorded"
    if is_late(base_date, now):
        return target, "too late: the source has no recent measurement"
    return target, None


# ------------------------------------------------------------------- forecasts

def input_table(series, weather):
    """Occupancy and weather in one daily table; missing days stay empty."""
    s = pd.Series(series, dtype=float)
    s.index = pd.to_datetime(s.index)
    days = pd.date_range(weather.index.min(), weather.index.max())
    return weather.reindex(days).assign(occupancy_total=s.reindex(days))


def forecast_days(package, table, days):
    """One-day forecasts; a day is skipped if the two previous measurements are missing."""
    x = build_features(table, **package["feature_options"])[package["columns"]]
    x = x.loc[x.index.isin(pd.to_datetime(list(days)))]
    x = x[x[["level", "change_1", "rain_sum90"]].notna().all(axis=1)]
    if x.empty:
        return pd.DataFrame(columns=["forecast", "low", "high", "same_change"])
    margin = package["margin"]
    middle = package["model"].predict(x)
    result = pd.DataFrame({
        "forecast": x["level"] + middle,
        # Three separate models: make sure their order is never violated.
        "low": x["level"] + pd.Series(package["low"].predict(x) - margin, x.index).clip(upper=middle),
        "high": x["level"] + pd.Series(package["high"].predict(x) + margin, x.index).clip(lower=middle),
        "same_change": x["level"] + x["change_1"],
    }).clip(0, 100).round(2)
    result.index = result.index.strftime("%Y-%m-%d")
    return result


def backtest(package, table, series, log):
    """Days without a recorded forecast: the test since 2026 and the days after it, which no model has seen."""
    t = pd.read_csv(c.REPORTS / "daily_forecasts.csv")
    t = t[t["period"] == "since_2026"].set_index("date")
    tested = pd.DataFrame({name: (t["previous_level"] + t[col]).round(2) for name, col in
                           {"forecast": "model", "low": "low", "high": "high", "same_change": "same_change"}.items()})
    later = [day for day in series if day > tested.index.max()]
    result = pd.concat([tested, forecast_days(package, table, later)])
    return result[~result.index.isin(log["forecasts"])]


def interval_scale(tested, log, series, target):
    """How much wider the interval must be, judged by the last measured days (see daily_model.py)."""
    t = pd.concat([tested, pd.DataFrame.from_dict(log["forecasts"], orient="index")])[["forecast", "low", "high"]]
    t = t.sort_index().astype(float)
    ratio = error_ratio(pd.Series(series, dtype=float).reindex(t.index), t["forecast"], t["low"], t["high"])
    known = ratio[ratio.index < target]
    return round(float(rolling_scale(known.reindex([*known.index, target])).iloc[-1]), 3)


def long_range(package, table, log, measurement, now):
    """Record the 30-90 day forecast; returns the path and scenarios for the page."""
    x = scenarios.starting_state(table, measurement["date"])
    if x is None:
        return None
    path = scenarios.forecast_path(package, table, x)
    base = {"base_date": measurement["date"], "base_value": measurement["value"]}
    if measurement["date"] not in log["long_range"] and not is_late(measurement["date"], now):
        log["long_range"][measurement["date"]] = {
            "recorded_at": now.isoformat(timespec="seconds"), "base_value": measurement["value"],
            "horizons": scenarios.log_entry(path)}
    return base | {"path": path, "scenarios": scenarios.run_scenarios(package, table, x)}


# ------------------------------------------------------------------- page data

def summary(rows):
    """Mean error of the model and of the simple rule, in percentage points."""
    full = [r for r in rows if r["actual"] is not None and r["forecast"] is not None]
    if not full:
        return {"days": 0}

    def mean(field):
        return round(sum(abs(r["actual"] - r[field]) for r in full) / len(full), 3)

    return {"days": len(full), "model": mean("forecast"), "same_change": mean("same_change")}


def long_range_summary(log, series):
    """Mean error of the recorded long-range forecasts whose target day has passed."""
    errors = {}
    for entry in log["long_range"].values():
        for h, f in entry["horizons"].items():
            if f["date"] in series:
                errors.setdefault(h, []).append(abs(f["forecast"] - series[f["date"]]))
    return {h: {"count": len(v), "mae": round(sum(v) / len(v), 2)} for h, v in errors.items()}


def site_data(log, series, tested, status, now):
    rows = []
    recorded = log["forecasts"]
    for day in sorted(set(series) | set(recorded)):
        row = {"date": day, "actual": series.get(day), "forecast": None, "recorded": day in recorded}
        source = recorded.get(day) or (tested.loc[day].to_dict() if day in tested.index else None)
        if source:
            row |= {k: source[k] for k in ("forecast", "low", "high", "same_change")}
        if day in recorded:
            row["recorded_at"] = recorded[day]["recorded_at"]
        rows.append(row)
    return {
        "updated_at": now.isoformat(timespec="seconds"),
        "status": status,
        "summary_recorded": summary([r for r in rows if r["recorded"]]),
        "summary_backtest": summary([r for r in rows if not r["recorded"]]),
        "days": rows,
    }


def main():
    package = joblib.load(c.MODELS / "daily_live.joblib")
    log = read_log()
    measurement = latest_measurement()
    add_measurement(log, measurement)
    # Our own two-decimal values are preferred to the rounded history of the source.
    series = measurement_history() | {day: m["value"] for day, m in log["measurements"].items()}
    table = input_table(series, extend_weather(live_weather()))

    now = datetime.now(TURKEY)
    target, obstacle = forecast_status(log, measurement["date"], now)
    status = obstacle
    if obstacle is None:
        result = forecast_days(package, table, [target])
        if target in result.index:
            # The interval is stored as the model gives it; the page multiplies its width by the scale.
            scale = interval_scale(backtest(package, table, series, log), log, series, target)
            log["forecasts"][target] = result.loc[target].to_dict() | {
                "recorded_at": now.isoformat(timespec="seconds"),
                "base_date": measurement["date"], "base_value": measurement["value"],
                "trained_until": package["trained_until"], "interval_scale": scale,
            }
            status = "new forecast recorded"
        else:
            status = "previous measurements are missing, no forecast"

    path = long_range(joblib.load(c.MODELS / "long_range.joblib"), table, log, measurement, now)
    write_safely(LOG, json.dumps(log, ensure_ascii=False, indent=1, sort_keys=True))
    data = site_data(log, series, backtest(package, table, series, log), status, now)
    data |= {"long_range": path, "long_range_recorded": long_range_summary(log, series)}
    write_safely(SITE_DATA, f"globalThis.SITE_DATA = {json.dumps(data, ensure_ascii=False)};\n")

    print(f"measurement {measurement['date']}: {measurement['value']}%")
    if target in log["forecasts"]:
        f = log["forecasts"][target]
        print(f"forecast    {target}: {f['forecast']}% ({f['low']} - {f['high']})")
    print("status:", status)
