"""The page shows the right days when the measurement is published, pending or late."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")


@pytest.fixture(scope="module")
def states():
    script = Path(__file__).with_name("page_states.js")
    run = subprocess.run(["node", str(script)], capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert run.returncode == 0, run.stderr
    return json.loads(run.stdout)


def test_published_shows_today_and_forecasts_tomorrow(states):
    s = states["published"]
    assert (s["last"]["date"], s["target"], s["last"]["actual"]) == ("2027-01-05", "2027-01-06", 71.5)
    assert s["last"]["forecast"] is not None and s["longRangeBase"] == "2027-01-05"
    assert s["expected"]["low"] <= s["expected"]["forecast"] <= s["expected"]["high"]


def test_pending_shows_yesterday_and_expects_today(states):
    s = states["pending"]
    assert (s["today"], s["last"]["date"], s["target"]) == ("2027-01-06", "2027-01-05", "2027-01-06")
    assert s["last"]["forecast"] is not None
    # A forecast that was shown does not change.
    assert s["expected"]["forecast"] == states["published"]["expected"]["forecast"]


def test_actual_is_compared_with_the_forecast_shown_before(states):
    assert states["nextDay"]["last"]["actual"] == 71.2
    assert states["nextDay"]["last"]["forecast"] == states["published"]["expected"]["forecast"]


def test_day_changes_at_midnight_in_turkey(states):
    assert states["night"]["today"] == states["night"]["target"] == "2027-01-06"


def test_late_measurement_is_bridged_up_to_today(states):
    assert (states["delayed"]["last"]["date"], states["delayed"]["target"]) == ("2027-01-05", "2027-01-08")
    assert states["delayed"]["expected"]["steps"] == 3


def test_no_forecast_is_made_up_from_old_or_missing_data(states):
    assert states["tooOld"].get("expected") is None and states["tooOld"]["tooOld"] and states["tooOld"]["delay"] == 15
    assert states["noWeather"].get("expected") is None and not states["noWeather"]["tooOld"]
    assert states["noWeather"]["last"]["actual"] == 71.5
    assert states["offline"]["live"] is False and states["offline"]["last"]["date"] == "2026-12-20"


def test_dams_are_fetched_once_per_measurement(states):
    assert [states[k]["damRequests"] for k in ("published", "pending", "nextDay")] == [10, 0, 10]
    first, pending, after = ({d["id"]: d for d in states[k]["dams"]["rows"]}
                             for k in ("published", "pending", "nextDay"))
    assert len(first) == 10 and all(d["expected"] is not None and d["forecast"] is not None for d in first.values())
    assert first["omerli"]["actual"] == 71.5 and first["pabucdere"]["actual"] == 12.5
    # The forecast shown yesterday is the one compared with today's value.
    assert after["omerli"]["forecast"] == pending["omerli"]["expected"] == first["omerli"]["expected"]


def test_page_works_without_dams(states):
    assert states["damsOffline"]["dams"] is None and states["damsOffline"]["expected"] is not None
    assert states["offline"]["dams"] is None
    assert all(d["expected"] is None for d in states["noWeather"]["dams"]["rows"])


def test_week_starts_with_the_expected_value(states):
    week = states["published"]["week"]
    assert [d["date"] for d in week] == [f"2027-01-{day:02d}" for day in range(6, 13)]
    assert week[0]["forecast"] == states["published"]["expected"]["forecast"]
    assert all(d["low"] <= d["forecast"] <= d["high"] and d["rain"] == 1 for d in week)
    # Measured yesterday: the week starts today. Three days late: only the days still ahead.
    assert (states["pending"]["week"][0]["date"], len(states["pending"]["week"])) == ("2027-01-06", 7)
    assert (states["delayed"]["week"][0]["date"], len(states["delayed"]["week"])) == ("2027-01-08", 5)
    assert states["tooOld"]["week"] == states["noWeather"]["week"] == []


def test_rain_is_the_mean_of_two_weather_models(states):
    assert all(day["rain"] == 2.5 for day in states["twoModels"]["week"])
    assert all(day["rain"] == 0.5 for day in states["negativeRain"]["week"])  # never below zero
    # Without the second model the page goes on with the first one.
    assert states["oneModel"]["week"] == states["published"]["week"]


def test_forecast_recorded_in_advance_is_shown_and_marked(states):
    last = states["recorded"]["days"][0]
    assert (last["date"], last["forecast"], last["actual"]) == ("2027-01-05", 71, 71.5)
    assert last["recordedAt"] == "2027-01-04T21:40:00+03:00"
    pending = states["recordedPending"]["days"][-1]
    assert (pending["forecast"], pending["actual"], pending["recordedAt"]) == (71, None, last["recordedAt"])
    # A forecast computed afterwards is never presented as recorded.
    assert all(not day["recordedAt"] for day in states["published"]["days"])
