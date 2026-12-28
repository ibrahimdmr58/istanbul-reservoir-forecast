"""Download the additional open sources into data/raw."""
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

import pandas as pd
import requests
from requests.adapters import HTTPAdapter
from urllib3.util import Retry

from . import config as c

PAST_FORECASTS_START = date(2024, 1, 20)  # nothing is archived before this


def get_json(url, **params):
    """Try again after short breaks: a scheduled run should not fail on a brief outage."""
    retry = Retry(total=4, backoff_factor=3, status_forcelist=(429, 500, 502, 503, 504))
    with requests.Session() as session:
        session.mount("https://", HTTPAdapter(max_retries=retry))
        response = session.get(url, params=params, timeout=(10, 120))
    response.raise_for_status()
    return response.json()


def merge_days(old, new):
    """Newer values win; days the source no longer offers are kept."""
    return sorted(({d["date"]: d for d in old} | {d["date"]: d for d in new}).values(), key=lambda d: d["date"])


def read_saved(filename):
    path = c.RAW / filename
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def download_weather():
    """Daily weather for all points in a single request."""
    # ERA5 lags by about five days; stopping seven days back keeps the last rows complete.
    end = (date.today() - timedelta(days=7)).isoformat()
    points = list(c.WEATHER_POINTS.items())
    data = get_json(
        c.OPEN_METEO_ARCHIVE,
        latitude=",".join(str(xy[0]) for _, xy in points),
        longitude=",".join(str(xy[1]) for _, xy in points),
        start_date=c.WEATHER_START,
        end_date=end,
        daily=",".join(c.WEATHER_COLUMNS),
        timezone="Europe/Istanbul",
    )
    parts = []
    for (name, _), point in zip(points, data, strict=True):
        part = pd.DataFrame(point["daily"]).rename(columns={"time": "date"})
        part.insert(1, "point", name)
        parts.append(part)
    table = pd.concat(parts, ignore_index=True)
    table.to_csv(c.RAW / c.FILE_WEATHER, index=False)
    return f"weather: {len(table)} rows, last day {end}"


def _past_forecasts(start, end, variables, **model):
    """Weather forecasts issued 1-7 days before each day, as daily values for every point."""
    points = list(c.WEATHER_POINTS.values())
    data = get_json(
        c.OPEN_METEO_PAST_FORECASTS,
        latitude=",".join(str(p[0]) for p in points),
        longitude=",".join(str(p[1]) for p in points),
        start_date=start.isoformat(), end_date=end.isoformat(), timezone="Europe/Istanbul",
        hourly=",".join(f"{v}_previous_day{lead}" for v in variables for lead in range(1, 8)),
        **model,
    )
    parts = []
    for name, point in zip(c.WEATHER_POINTS, data, strict=True):
        hours = pd.DataFrame(point["hourly"])
        days = hours.groupby(hours.pop("time").str[:10].rename("date"))
        for lead in range(1, 8):
            part = pd.DataFrame({
                v: days[f"{v}_previous_day{lead}"].mean() if v == "temperature_2m"
                else days[f"{v}_previous_day{lead}"].sum(min_count=20) for v in variables}).reset_index()
            part.insert(1, "point", name)
            part.insert(2, "lead", lead)
            parts.append(part)
    return pd.concat(parts).round(3)


def download_past_forecasts():
    """Only the missing days are requested: the full archive takes several minutes."""
    path = c.RAW / c.FILE_PAST_FORECASTS
    parts = [pd.read_csv(path)] if path.exists() else []
    start = date.fromisoformat(parts[0]["date"].max()) + timedelta(days=1) if parts else PAST_FORECASTS_START
    last = date.today() - timedelta(days=7)
    while start <= last:
        end = min(start + timedelta(days=240), last)
        variables = ("precipitation", "temperature_2m", "snowfall", "et0_fao_evapotranspiration")
        first = _past_forecasts(start, end, variables)
        second = _past_forecasts(start, end, ("precipitation",), models=c.SECOND_WEATHER_MODEL)
        parts.append(first.merge(second.rename(columns={"precipitation": "precipitation_second"}),
                                 on=["date", "point", "lead"], how="left"))
        start = end + timedelta(days=1)
    table = pd.concat(parts, ignore_index=True)
    table.to_csv(path, index=False)
    return f"past weather forecasts: {len(table)} rows, last day {table['date'].max()}"


def download_occupancy():
    """The 2026 daily series and the DSI series from dolulukorani.com (CC BY 4.0)."""
    data, saved = get_json(c.OCCUPANCY_API + "/history", days="all"), read_saved(c.FILE_OCCUPANCY_HISTORY)
    for series in ("data", "dsi_official"):
        data[series] = merge_days(saved.get(series, []), data[series])
    data["count"] = len(data["data"])
    (c.RAW / c.FILE_OCCUPANCY_HISTORY).write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    return f"occupancy: {data['count']} days, last day {data['data'][-1]['date']}"


def download_dams():
    """The 2026 daily series of each dam."""
    saved = read_saved(c.FILE_DAMS_2026)
    data = {dam: merge_days(saved.get(dam, []), get_json(f"{c.DAM_API}/{dam_id}/history", days="all")["data"])
            for dam, dam_id in c.DAM_API_IDS.items()}
    (c.RAW / c.FILE_DAMS_2026).write_text(json.dumps(data, indent=1), encoding="utf-8")
    return f"dams: {', '.join(f'{dam} {len(days)}' for dam, days in data.items())}"


def download_ibb(resource_id, filename):
    """Yearly reference data. The IBB portal does not answer every network, GitHub's servers among
    them, and no forecast depends on this file, so an earlier copy is kept if there is one."""
    try:
        result = get_json(c.IBB_API, resource_id=resource_id, limit=5000)["result"]
    except (requests.ConnectionError, requests.Timeout):
        if not (c.RAW / filename).exists():
            raise
        return f"{filename}: the IBB portal did not answer, the saved file is kept"
    table = pd.DataFrame(result["records"])
    if len(table) != result["total"]:
        raise RuntimeError(f"{filename}: got {len(table)} of {result['total']} rows")
    table.to_csv(c.RAW / filename, index=False, encoding="utf-8")
    return f"{filename}: {len(table)} rows"


def main():
    jobs = [
        download_weather,
        download_past_forecasts,
        download_occupancy,
        download_dams,
        lambda: download_ibb(c.IBB_POPULATION_ID, c.FILE_POPULATION),
    ]
    with ThreadPoolExecutor(len(jobs)) as pool:
        for future in [pool.submit(job) for job in jobs]:
            print(future.result())
