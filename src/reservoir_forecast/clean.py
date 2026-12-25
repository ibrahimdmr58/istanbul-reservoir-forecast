"""Clean the raw files and write the tables in data/processed."""
import json

import numpy as np
import pandas as pd

from . import config as c

# Raw column names, spelled as in the source files.
DAM_NAMES = {
    "Omerli": "omerli", "Darlik": "darlik", "Elmali": "elmali", "Terkos": "terkos",
    "Alibey": "alibey", "Buyukcekmece": "buyukcekmece", "B.cekmece": "buyukcekmece",
    "Sazlidere": "sazlidere", "Kazandere": "kazandere", "Pabucdere": "pabucdere",
    "Istrancalar": "istrancalar", "istirancalar": "istrancalar",
}

# Every dam jumps impossibly on this day (e.g. Omerli 11.8 -> 70.3 -> 12.1).
# The total for the day comes from the other occupancy file.
BAD_DAM_DAYS = [pd.Timestamp("2007-12-25")]

DISTRICT_FIXES = {
    "B.ÇEKMECE": "BÜYÜKÇEKMECE", "K.ÇEKMECE": "KÜÇÜKÇEKMECE",
    "G.O.PAŞA": "GAZİOSMANPAŞA", "GOP": "GAZİOSMANPAŞA",
    "SALTANGAZİ": "SULTANGAZİ", "EYÜP": "EYÜPSULTAN",
}
OUTSIDE_ISTANBUL = ["GEBZE-İSKİ", "KOCAELİ"]


def read_raw(filename):
    return pd.read_csv(c.RAW / filename, encoding="utf-8-sig")


def district_name(name):
    """Upper-case with Turkish rules and map abbreviations to one name."""
    name = str(name).strip().replace("i", "İ").replace("ı", "I").upper()
    return DISTRICT_FIXES.get(name, name)


# ---------------------------------------------------------------- daily table

def dam_occupancy():
    """Dam occupancy in percent, with the corrupted 2023 block repaired."""
    d = read_raw(c.FILE_DAMS).drop(columns="_id").rename(columns=DAM_NAMES)
    d["Tarih"] = pd.to_datetime(d["Tarih"])

    # 1 April - 8 August 2023: values are on a 0-100 scale and day/month are swapped
    # for the first 12 days of each month.
    broken = (d[c.DAMS] > 1.1).any(axis=1)
    fixed = d.loc[broken, "Tarih"].map(
        lambda t: pd.Timestamp(t.year, t.day, t.month) if t.day <= 12 else t)
    if not fixed.diff().dropna().eq(pd.Timedelta(days=1)).all():
        raise ValueError("Swapping day and month did not make the broken block consecutive")
    d.loc[broken, "Tarih"] = fixed
    d.loc[~broken, c.DAMS] *= 100

    d = d.set_index("Tarih").sort_index()
    d.loc[BAD_DAM_DAYS, c.DAMS] = np.nan
    return d[c.DAMS]


def total_occupancy(dams):
    """City total: capacity-weighted mean of the dams, followed by the 2026 series."""
    capacity = pd.Series(c.CAPACITY_M3)
    total = dams.mul(capacity).sum(axis=1, skipna=False) / capacity.sum()
    source = pd.Series("ibb_dams", index=total.index)

    published = read_raw(c.FILE_TOTAL)
    published = published.set_index(pd.to_datetime(published["DATE"]))["GENERAL_DAM_OCCUPANCY_RATE"]
    for day in total.index[total.isna()]:
        total[day] = published[day]
        source[day] = "ibb_total"

    history = json.loads((c.RAW / c.FILE_OCCUPANCY_HISTORY).read_text("utf-8"))
    recent = pd.DataFrame(history["data"])
    recent = recent.set_index(pd.to_datetime(recent["date"]))["fill_rate"].astype(float)
    if recent.index.min() <= total.index.max():
        raise ValueError("The two occupancy series overlap")
    return pd.DataFrame({
        "occupancy_total": pd.concat([total, recent]),
        "occupancy_source": pd.concat([source, pd.Series("dolulukorani.com", index=recent.index)]),
    })


def recent_dams():
    """The 2026 series of each dam."""
    data = json.loads((c.RAW / c.FILE_DAMS_2026).read_text("utf-8"))
    t = pd.DataFrame({dam: {d["date"]: d["fill_rate"] for d in days} for dam, days in data.items()}, dtype=float)
    t.index = pd.to_datetime(t.index)
    return t[c.DAMS].sort_index()


def dam_rain_and_consumption():
    d = read_raw(c.FILE_RAIN).drop(columns="_id")
    consumption = next(name for name in d.columns if "tuketim" in name)
    d = d.rename(columns=DAM_NAMES | {consumption: "consumption_m3"})
    d = d.set_index(pd.to_datetime(d["Tarih"])).drop(columns="Tarih")
    return d.rename(columns={dam: f"rain_{dam}_mm" for dam in c.DAMS}).round(2)


def weather():
    """Mean of the five points, plus the precipitation of each point."""
    w = pd.read_csv(c.RAW / c.FILE_WEATHER, parse_dates=["date"])
    mean = w.groupby("date")[list(c.WEATHER_COLUMNS)].mean().round(2).rename(columns=c.WEATHER_COLUMNS)
    by_point = w.pivot(index="date", columns="point", values="precipitation_sum")
    return mean.join(by_point.add_prefix("precip_").add_suffix("_mm"))


def daily_table():
    dams = dam_occupancy()
    total = total_occupancy(dams)
    days = pd.date_range(total.index.min(), total.index.max(), name="date")
    table = (
        total.join(pd.concat([dams, recent_dams()]).add_prefix("occupancy_"))
        .reindex(days)
        .join(dam_rain_and_consumption())
        .join(weather())
    )
    occupancy = [col for col in table if col.startswith("occupancy_") and col != "occupancy_source"]
    table[occupancy] = table[occupancy].round(3)
    return table


# ------------------------------------------------------------- district tables

def population():
    p = pd.read_csv(c.RAW / c.FILE_POPULATION)
    ages = [col for col in p.columns if col.startswith(("Erkek ve", "Kadin ve"))]
    p["population"] = p[ages].apply(pd.to_numeric, errors="coerce").sum(axis=1)
    p["district"] = p["Ilce"].map(district_name)
    p["year"] = p["Yil"].astype(int)
    return p.groupby(["district", "year"], as_index=False)["population"].sum()


def district_monthly_2023():
    d = read_raw(c.FILE_DISTRICT_2023).drop(columns="_id")
    d = d[d["ILCELER"].notna() & (d["ILCELER"] != "GENEL TOPLAM")]
    d = d.melt("ILCELER", var_name="period", value_name="consumption_m3")
    d["month"] = d["period"].astype(float).astype(int) % 100
    d["district"] = d["ILCELER"].map(district_name)
    median = d.groupby("district")["consumption_m3"].transform("median")
    d["suspicious"] = d["consumption_m3"] / median > 3
    d["year"] = 2023
    return d[["district", "year", "month", "consumption_m3", "suspicious"]].sort_values(["district", "month"])


def district_yearly(monthly_2023):
    old = read_raw(c.FILE_DISTRICT_OLD).drop(columns="_id").melt(
        "ILCE", var_name="year", value_name="consumption_m3")
    old["district"] = old["ILCE"].map(district_name)
    old["year"] = old["year"].astype(float).astype(int)
    # The 2000-2004 totals are about a fifth of the city total; for 2015 the newer file is used.
    old = old[old["year"].between(2005, 2014) & ~old["district"].isin(OUTSIDE_ISTANBUL)]

    new = read_raw(c.FILE_DISTRICT_NEW).drop(columns="_id").melt(
        "Ilce", var_name="year", value_name="consumption_m3")
    new["district"] = new["Ilce"].map(district_name)
    new["year"] = new["year"].str[:4].astype(int)

    last = monthly_2023.groupby(["district", "year"], as_index=False)["consumption_m3"].sum()
    parts = {"ibb_2000_2015": old, "ibb_2015_2022": new, "ibb_2023_monthly_sum": last}
    t = pd.concat([part.assign(source=name) for name, part in parts.items()])
    t = t[["district", "year", "consumption_m3", "source"]].sort_values(["district", "year"])

    # Today's 39 districts did not exist before 2009; those years are not comparable.
    t["old_boundary"] = t["year"] < 2009
    current = t["consumption_m3"].where(~t["old_boundary"])
    # A five-year median: a mean would also flag the neighbours of a wrong year.
    typical = current.groupby(t["district"]).transform(
        lambda s: s.rolling(5, center=True, min_periods=3).median())
    ratio = current / typical
    t["suspicious"] = (ratio > 1.3) | (ratio < 0.7)

    t = t.merge(population(), on=["district", "year"], how="left")
    days = np.where(pd.to_datetime(t["year"].astype(str)).dt.is_leap_year, 366, 365)
    t["litres_per_person_day"] = (t["consumption_m3"] * 1000 / t["population"] / days).round(1)
    t.loc[t["old_boundary"], "litres_per_person_day"] = np.nan
    return t.reset_index(drop=True)


# ----------------------------------------------------------------- city tables

def monthly_supply(daily):
    d = read_raw(c.FILE_MONTHLY).drop(columns=["_id", "Ay"])
    d.index = range(1, 13)
    d.columns = d.columns.astype(float).astype(int)
    d = d.rename_axis("month").reset_index().melt("month", var_name="year", value_name="m3").dropna()
    # Thousand m3 in 2009-2019, m3 from 2020 on.
    d["m3"] = d["m3"].where(d["m3"] > 1e6, d["m3"] * 1000)
    d["source"] = "ibb_monthly"

    # The December 2019 record is incomplete (51.3 million); use the sum of the daily records.
    december = daily.loc["2019-12", "consumption_m3"]
    row = (d["year"] == 2019) & (d["month"] == 12)
    if december.count() != 31 or row.sum() != 1:
        raise ValueError("Daily records for December 2019 are incomplete")
    d.loc[row, ["m3", "source"]] = [float(december.sum()), "daily_sum"]
    d["m3"] = d["m3"].astype("int64")
    return d[["year", "month", "m3", "source"]].sort_values(["year", "month"])


def yearly_water(monthly):
    y = read_raw(c.FILE_YEARLY).rename(columns={"YIL": "year", "TOPLAM M3": "consumption_m3"})
    totals = monthly.groupby("year")["m3"].agg(["sum", "count"])
    supplied = totals.loc[totals["count"] == 12, "sum"].rename("supplied_m3")
    return y[["year", "consumption_m3"]].merge(supplied, on="year", how="left").astype({"supplied_m3": "Int64"})


def main():
    c.PROCESSED.mkdir(parents=True, exist_ok=True)
    daily = daily_table()
    monthly_2023 = district_monthly_2023()
    monthly = monthly_supply(daily)
    tables = {
        "istanbul_daily": daily.reset_index(),
        "district_yearly": district_yearly(monthly_2023),
        "district_monthly_2023": monthly_2023,
        "monthly_supply": monthly,
        "yearly_water": yearly_water(monthly),
    }
    for name, table in tables.items():
        # utf-8-sig so that Excel shows Turkish letters correctly.
        table.to_csv(c.PROCESSED / f"{name}.csv", index=False, encoding="utf-8-sig")
        print(f"{name}: {len(table)} rows, {table.shape[1]} columns")
