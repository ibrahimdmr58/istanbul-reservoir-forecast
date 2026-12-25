"""Command line entry point: run the whole pipeline with one command.

    reservoir-forecast run              run the steps whose inputs or code changed
    reservoir-forecast run --force      run every step
    reservoir-forecast run --only chain run a single step
    reservoir-forecast run --refresh    download the sources again first
    reservoir-forecast status           show which steps are up to date
    reservoir-forecast record           record today's measurement and forecasts
"""
import argparse
import hashlib
import json
import sys
import time
from dataclasses import dataclass
from importlib import import_module
from pathlib import Path

from . import config as c

STATE = c.ROOT / ".pipeline" / "state.json"
CODE = Path(__file__).parent


@dataclass(frozen=True)
class Step:
    name: str
    module: str
    inputs: tuple[Path, ...]
    outputs: tuple[Path, ...]
    uses: tuple[str, ...] = ()  # other modules whose code affects the result

    def run(self):
        import_module(f".{self.module}", __package__).main()


RAW_IBB = tuple(c.RAW / f for f in (
    c.FILE_DAMS, c.FILE_TOTAL, c.FILE_RAIN, c.FILE_MONTHLY, c.FILE_YEARLY,
    c.FILE_DISTRICT_OLD, c.FILE_DISTRICT_NEW, c.FILE_DISTRICT_2023))
RAW_DOWNLOADED = tuple(c.RAW / f for f in (
    c.FILE_WEATHER, c.FILE_PAST_FORECASTS, c.FILE_OCCUPANCY_HISTORY, c.FILE_DAMS_2026, c.FILE_POPULATION, c.FILE_MELEN))
TABLES = tuple(c.PROCESSED / f"{t}.csv" for t in (
    "istanbul_daily", "district_yearly", "district_monthly_2023", "monthly_supply", "yearly_water"))
DAILY, DISTRICTS, YEARLY = TABLES[0], TABLES[1:3], TABLES[4]


def report(name):
    return c.REPORTS / name


DAILY_MODEL, LONG_MODEL, DAM_MODEL = (c.MODELS / f"{m}.joblib" for m in ("daily", "long_range", "dams"))
DAILY_LIVE, DAM_LIVE = (c.MODELS / f"{m}_live.joblib" for m in ("daily", "dams"))

STEPS = [
    Step("download", "download", (), RAW_DOWNLOADED),
    Step("clean", "clean", RAW_IBB + RAW_DOWNLOADED, TABLES),
    Step("quality", "quality", (*TABLES, c.RAW / c.FILE_TOTAL), (report("data_quality.json"),)),
    Step("daily-model", "daily_model", (DAILY,),
         (DAILY_MODEL, report("daily_model.json"), report("daily_forecasts.csv"))),
    Step("chain", "chain", (DAILY, DAILY_MODEL), (report("chain.json"),), ("daily_model",)),
    Step("long-range", "long_range", (DAILY,),
         (LONG_MODEL, report("long_range.json"), report("long_range_forecasts.csv")), ("water_balance",)),
    Step("week-ahead", "week_ahead",
         (DAILY, DAILY_MODEL, LONG_MODEL, c.RAW / c.FILE_PAST_FORECASTS, c.RAW / c.FILE_OCCUPANCY_HISTORY),
         (report("week_ahead.json"),), ("chain", "daily_model", "long_range", "dsi_test")),
    Step("dam-model", "dam_model", (DAILY,), (DAM_MODEL, report("dam_model.json")), ("daily_model",)),
    Step("live-models", "live_models", (DAILY, DAILY_MODEL, DAM_MODEL),
         (DAILY_LIVE, DAM_LIVE, report("live_models.json")), ("daily_model", "dam_model")),
    Step("explain", "explain", (DAILY, DAILY_MODEL, LONG_MODEL), (report("explanations.json"),),
         ("daily_model", "long_range")),
    Step("dsi-test", "dsi_test", (DAILY, DAILY_MODEL, LONG_MODEL, c.RAW / c.FILE_OCCUPANCY_HISTORY),
         (report("dsi_test.json"),), ("chain", "daily_model", "long_range", "water_balance")),
    Step("districts", "districts", (*DISTRICTS, YEARLY), (report("districts.csv"), report("district_groups.json"))),
    Step("figures", "figures",
         (*TABLES, *(report(f) for f in (
             "daily_model.json", "daily_forecasts.csv", "long_range.json", "districts.csv", "dam_model.json",
             "explanations.json", "week_ahead.json"))),
         tuple(c.FIGURES / f"{n}.png" for n in (
             "occupancy_history", "daily_error", "daily_recent", "long_range_error", "supply_and_use", "districts",
             "dam_error", "explanations", "week_ahead"))),
    Step("export-web", "export_web",
         (DAILY_LIVE, LONG_MODEL, DAM_LIVE, c.RAW / c.FILE_WEATHER, *(report(f) for f in (
             "chain.json", "daily_model.json", "week_ahead.json", "long_range.json", "dam_model.json",
             "districts.csv"))),
         (c.DEMO / "model.js",), ("clean", "long_range")),
]


def fingerprint(step):
    """Hash of the inputs and the code of a step."""
    digest = hashlib.sha256()
    code = [CODE / f"{m}.py" for m in ("config", step.module, *step.uses)]
    for path in (*code, *step.inputs):
        digest.update(path.name.encode())
        digest.update(path.read_bytes() if path.exists() else b"missing")
    return digest.hexdigest()


def read_state():
    return json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else {}


def is_current(step, state):
    if not all(path.exists() for path in step.outputs):
        return False
    # Downloads are refreshed only on request: the sources change every day.
    return step.name == "download" or state.get(step.name, {}).get("fingerprint") == fingerprint(step)


def run(only=None, force=False, refresh=False):
    state = read_state()
    for step in STEPS:
        if only and step.name != only:
            continue
        wanted = only or (refresh if step.name == "download" else force)
        if not wanted and is_current(step, state):
            print(f"[skip] {step.name}")
            continue
        print(f"[run]  {step.name}", flush=True)
        start = time.perf_counter()
        step.run()
        missing = [path.name for path in step.outputs if not path.exists()]
        if missing:
            raise RuntimeError(f"{step.name} did not write {', '.join(missing)}")
        seconds = round(time.perf_counter() - start, 1)
        state[step.name] = {"fingerprint": fingerprint(step), "seconds": seconds}
        STATE.parent.mkdir(exist_ok=True)
        STATE.write_text(json.dumps(state, indent=2), encoding="utf-8")
        print(f"[done] {step.name} ({seconds} s)", flush=True)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(prog="reservoir-forecast", description="Istanbul reservoir forecasting pipeline")
    commands = parser.add_subparsers(dest="command", required=True)
    runner = commands.add_parser("run", help="run the pipeline")
    runner.add_argument("--only", choices=[s.name for s in STEPS], help="run a single step")
    runner.add_argument("--force", action="store_true", help="run steps even if nothing changed")
    runner.add_argument("--refresh", action="store_true", help="download the sources again")
    commands.add_parser("status", help="show which steps are up to date")
    commands.add_parser("record", help="record today's measurement and forecasts")
    args = parser.parse_args()
    if args.command == "run":
        run(args.only, args.force, args.refresh)
    elif args.command == "record":
        from . import record
        record.main()
    else:
        state = read_state()
        for step in STEPS:
            print(f"{'current' if is_current(step, state) else 'stale':8s} {step.name}")


if __name__ == "__main__":
    main()
