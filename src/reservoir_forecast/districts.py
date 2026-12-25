"""District analysis: use per person, growth, summer effect and groups of similar districts."""
import json

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.metrics import silhouette_score
from sklearn.preprocessing import StandardScaler

from . import config as c

FIRST, LAST = 2016, 2023
GROUPS = 4


def indicators():
    d = c.read_table("district_yearly")
    clean = d[~d["suspicious"]]
    consumption = clean.pivot(index="district", columns="year", values="consumption_m3")
    population = d.pivot(index="district", columns="year", values="population")
    per_person = clean.pivot(index="district", columns="year", values="litres_per_person_day")

    # The district files add up to 86% of the city total in 2016 and 100% in 2023, so raw growth is
    # inflated. The district's share is combined with the real growth of the city instead.
    city = c.read_table("yearly_water").set_index("year")["consumption_m3"]
    share = consumption / consumption.sum()
    growth = share[LAST] / share[FIRST] * (city[LAST] / city[FIRST])

    m = c.read_table("district_monthly_2023")
    m = m[~m["suspicious"]].pivot(index="district", columns="month", values="consumption_m3")
    return pd.DataFrame({
        "population_2023": population[LAST],
        "litres_per_person_day": per_person[[2021, 2022, 2023]].mean(axis=1).round(1),
        "consumption_growth_pct": ((growth - 1) * 100).round(1),
        "population_growth_pct": ((population[LAST] / population[FIRST] - 1) * 100).round(1),
        "summer_winter_ratio": (m[[7, 8, 9]].mean(axis=1) / m[[1, 2, 3]].mean(axis=1)).round(2),
    })


def cluster(t):
    """Group similar districts with k-means; groups are numbered by use per person."""
    z = StandardScaler().fit_transform(pd.DataFrame({
        "per_person": np.log(t["litres_per_person_day"]),
        "consumption": np.log1p(t["consumption_growth_pct"] / 100),
        "population": np.log1p(t["population_growth_pct"] / 100),
        "summer": np.log(t["summer_winter_ratio"]),
    }))
    silhouette = {k: round(float(silhouette_score(
        z, KMeans(k, n_init=20, random_state=0).fit_predict(z))), 3) for k in range(2, 7)}
    label = KMeans(GROUPS, n_init=20, random_state=0).fit_predict(z)
    order = t["litres_per_person_day"].groupby(label).median().sort_values().index
    return pd.Series(label, t.index).map({g: i + 1 for i, g in enumerate(order)}), silhouette


def main():
    t = indicators()
    t["group"], silhouette = cluster(t)
    t = t.sort_values(["group", "litres_per_person_day"])
    c.REPORTS.mkdir(exist_ok=True)
    t.to_csv(c.REPORTS / "districts.csv", encoding="utf-8-sig")
    summary = t.groupby("group").agg(
        districts=("population_2023", "size"), population=("population_2023", "sum"),
        litres_per_person_day=("litres_per_person_day", "median"),
        consumption_growth_pct=("consumption_growth_pct", "median"),
        population_growth_pct=("population_growth_pct", "median"),
        summer_winter_ratio=("summer_winter_ratio", "median")).round(2)
    (c.REPORTS / "district_groups.json").write_text(json.dumps(
        {"silhouette": silhouette, "groups": summary.to_dict("index")}, indent=2), encoding="utf-8")
    print(f"silhouette {silhouette}\n{summary}")
