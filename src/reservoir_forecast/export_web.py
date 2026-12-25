"""Write the trained models, past weather and test results to demo/model.js for the browser.

Needed only when the models are retrained.
"""
import base64
import json

import joblib
import numpy as np
import pandas as pd

from . import config as c
from .clean import weather
from .long_range import CONDITIONAL_COLUMNS

TARGET = c.DEMO / "model.js"


def pack(trees, base):
    """Store trees in flat arrays. feature = -1 marks a leaf; value is a threshold or a leaf value."""
    root, feature, value, left, right = [], [], [], [], []
    for nodes in trees:
        first = len(feature)
        root.append(first)
        for f, v, lo, hi in nodes:
            feature.append(f)
            value.append(v)
            left.append(first + lo)
            right.append(first + hi)

    def b64(array, dtype):
        return base64.b64encode(np.asarray(array, dtype).tobytes()).decode()

    return {"base": base, "root": b64(root, "<u4"), "feature": b64(feature, "i1"),
            "value": b64(value, "<f8"), "left": b64(left, "<u4"), "right": b64(right, "<u4")}


def pack_sklearn(model):
    trees = []
    for (predictor,) in model._predictors:
        nodes = predictor.nodes
        if nodes["is_categorical"].any():
            raise ValueError("Categorical splits are not supported")
        trees.append([(-1, float(n["value"]), 0, 0) if n["is_leaf"] else
                      (int(n["feature_idx"]), float(n["num_threshold"]), int(n["left"]), int(n["right"]))
                      for n in nodes])
    return pack(trees, float(np.ravel(model._baseline_prediction)[0]))


def pack_lightgbm(model):
    def walk(node, nodes):
        position = len(nodes)
        nodes.append(None)
        if "leaf_value" in node:
            nodes[position] = (-1, node["leaf_value"], 0, 0)
        else:
            if node["decision_type"] != "<=":
                raise ValueError("Unexpected split type")
            left, right = walk(node["left_child"], nodes), walk(node["right_child"], nodes)
            nodes[position] = (node["split_feature"], node["threshold"], left, right)
        return position

    trees = []
    for tree in model.booster_.dump_model()["tree_info"]:
        nodes = []
        walk(tree["tree_structure"], nodes)
        trees.append(nodes)
    return pack(trees, 0.0)


def read_report(name):
    return json.loads((c.REPORTS / f"{name}.json").read_text(encoding="utf-8"))


def main():
    daily, long_range = joblib.load(c.MODELS / "daily_live.joblib"), joblib.load(c.MODELS / "long_range.joblib")
    dams, dam_report = joblib.load(c.MODELS / "dams_live.joblib"), read_report("dam_model")
    chain, test, week = read_report("chain"), read_report("long_range"), read_report("week_ahead")
    if long_range["selected"] != "conditional" or daily["feature_options"]:
        raise ValueError("demo/forecast.js was not written for this model")
    w = weather()[["precip_mm", "et0_mm"]].loc["2001":].dropna()
    if (np.diff(w.index) != np.timedelta64(1, "D")).any():
        raise ValueError("The weather archive has missing days")
    districts = json.loads(pd.read_csv(c.REPORTS / "districts.csv", encoding="utf-8-sig").to_json(orient="records"))
    data = {
        "trained_until": daily["trained_until"], "long_range_trained_until": long_range["trained_until"],
        "daily": {"columns": daily["columns"], "margin": daily["margin"], "scale": chain["scale"],
                  **{k: pack_sklearn(daily[k]) for k in ("model", "low", "high")}},
        "week": {"scale": week["scale"]},
        "dams": {
            "columns": dams["columns"], "model": pack_sklearn(dams["model"]),
            "list": [{"id": dam, "api_id": c.DAM_API_IDS[dam], "capacity": c.CAPACITY_M3[dam] / 1e6,
                      "point": list(c.WEATHER_POINTS).index(c.DAM_POINTS[dam]),
                      "mae": dam_report["test_2019_2024"][dam]["model"]} for dam in c.DAMS]},
        "long_range": {
            "columns": CONDITIONAL_COLUMNS, "margin": long_range["margin"],
            "conditional": pack_lightgbm(long_range["conditional"]),
            "weights": list(long_range["balance"].weights),
            "correction": pack_lightgbm(long_range["balance"].correction)},
        "tests": {"week": week["since_2026"],
                  "interval": read_report("daily_model")["since_2026"]["interval"]["rolling"],
                  "chain": chain["test_2019_2024"], "long_range": test["test_2019_2024"],
                  "long_range_since_2026": test["since_2026"]},
        "districts": districts,
        "weather_points": list(c.WEATHER_POINTS.values()),
        # Mean of the points in thousandths of a millimetre, as integers to keep the file small.
        "weather": {"first_day": f"{w.index[0]:%Y-%m-%d}",
                    "rain": (w["precip_mm"] * 1000).round().astype(int).tolist(),
                    "et0": (w["et0_mm"] * 1000).round().astype(int).tolist()},
    }
    text = json.dumps(data, separators=(",", ":"), ensure_ascii=False)
    TARGET.write_text(f"globalThis.MODEL = {text};\n", encoding="utf-8")
    print(f"{TARGET.name}: {TARGET.stat().st_size / 1e6:.1f} MB")
