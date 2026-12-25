"""Draw the figures in reports/figures."""
import json

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

from . import config as c

BLUE, ORANGE, LIGHT_GREY = "#257de0", "#f47230", "#c4c4c4"
TEXT, MUTED, GRID = "#191919", "#666666", "#e6e6e6"
IBB = "Source: IBB Open Data Portal (ISKI)"
RECENT_DAYS = 85

plt.rcParams.update({
    "font.family": "sans-serif", "font.sans-serif": ["Segoe UI", "DejaVu Sans"], "font.size": 10.5,
    "text.color": TEXT, "axes.labelcolor": MUTED, "xtick.color": MUTED, "ytick.color": MUTED,
    "axes.edgecolor": GRID, "axes.spines.top": False, "axes.spines.right": False,
    "axes.spines.left": False, "axes.grid": True, "axes.grid.axis": "y",
    "axes.axisbelow": True, "grid.color": GRID, "grid.linewidth": 0.8,
    "xtick.major.size": 0, "ytick.major.size": 0, "lines.solid_capstyle": "round",
})


def new_figure(title, subtitle, height=4.4, columns=1, **margins):
    margins = {"top": 0.80, "left": 0.07, "right": 0.95, "bottom": 0.16} | margins
    fig, axes = plt.subplots(1, columns, figsize=(10, height), dpi=150, sharey=True)
    fig.subplots_adjust(**margins)
    fig.text(0.07, 1 - 0.264 / height, title, fontsize=14, fontweight="semibold", va="center")
    fig.text(0.07, 1 - 0.55 / height, subtitle, fontsize=10.5, color=MUTED, va="center")
    return fig, axes


def save(fig, name, source):
    fig.text(0.07, 0.11 / fig.get_figheight(), source, fontsize=8.5, color=MUTED)
    fig.savefig(c.FIGURES / f"{name}.png", facecolor="white")
    plt.close(fig)


def grouped_bars(ax, groups, series, digits):
    """series: (label, colour, values)."""
    width = 0.84 / len(series)
    top = max(max(values) for *_, values in series)
    for i, (label, colour, values) in enumerate(series):
        x = [k + (i - (len(series) - 1) / 2) * width for k in range(len(groups))]
        ax.bar(x, values, width=width * 0.9, color=colour, label=label)
        for xi, v in zip(x, values, strict=True):
            ax.text(xi, v + top * 0.015, f"{v:.{digits}f}", ha="center", va="bottom", fontsize=9.5)
    ax.set_xticks(range(len(groups)), groups)
    ax.set_yticks([])


def occupancy_history(daily):
    s = daily["occupancy_total"]
    fig, ax = new_figure(f"Istanbul's reservoirs, 2000-{s.index[-1].year}", "Total occupancy, daily, %")
    ax.plot(s.index, s, color=BLUE, lw=1.6)
    gap = pd.Timestamp("2024-02-20"), pd.Timestamp("2026-04-15")
    ax.axvspan(*gap, color="#f4f4f4", lw=0)
    ax.text(gap[0] + (gap[1] - gap[0]) / 2, 50, "no daily\nISKI series", ha="center", va="center",
            fontsize=9, color=MUTED)
    lowest = s.idxmin()
    ax.plot(lowest, s.min(), "o", ms=8, color=BLUE, mec="white", mew=1.5)
    ax.annotate(f"{s.min():.1f}% ({lowest:%d %b %Y})", (lowest, s.min()), xytext=(10, -3),
                textcoords="offset points", fontsize=9.5)
    ax.set_ylim(0, 102)
    ax.margins(x=0.01)
    save(fig, "occupancy_history", IBB + "; since 2026: dolulukorani.com")


def daily_error(report):
    periods = ["test_2019_2024", "since_2026"]
    fig, ax = new_figure("Next-day forecast: the model and two simple rules",
                         "Mean absolute error of the next-day forecast, percentage points (lower is better)")
    grouped_bars(ax, [f"{name}\n({report[p]['model']['days']} days)" for p, name in
                      zip(periods, ("2019 - February 2024", "Since April 2026"), strict=True)],
                 [(label, colour, [report[p][m]["mae"] for p in periods]) for m, label, colour in (
                     ("unchanged", "Unchanged", LIGHT_GREY), ("same_change", "Same change as yesterday", ORANGE),
                     ("model", "Model", BLUE))], digits=2)
    ax.set_ylim(top=ax.get_ylim()[1] * 1.12)
    ax.legend(frameon=False, ncols=3, loc="upper left", bbox_to_anchor=(0, 1.06))
    save(fig, "daily_error", "Source: reports/daily_model.json")


def daily_recent(forecasts):
    t = forecasts[forecasts["period"] == "since_2026"].asfreq("D").iloc[-RECENT_DAYS:]
    base = t["previous_level"]
    fig, ax = new_figure(f"Next-day forecast and measured value, {t.index[0]:%B} - {t.index[-1]:%B %Y}",
                         "Total occupancy, %. The model was trained on data up to February 2024 only")
    ax.fill_between(t.index, base + t["low"], base + t["high"], color=BLUE, alpha=0.15, lw=0, label="80% interval")
    ax.plot(t.index, base + t["actual"], color=MUTED, lw=2, marker="o", ms=2.5, label="Measured")
    ax.plot(t.index, base + t["model"], "o", color=BLUE, ms=5, mec="white", mew=0.7, label="Forecast")
    ticks = [day for day in t.index if day.day in (1, 15)]
    ax.set_xticks(ticks, [f"{day.day} {day:%b}" for day in ticks])
    ax.legend(frameon=False, ncols=3, loc="upper left")
    save(fig, "daily_recent", "Source: dolulukorani.com, Open-Meteo; gaps are days missing at the source")


def long_range_error(report):
    fig, axes = new_figure("Long-range forecast: the model and two simple rules",
                           "Mean absolute error, percentage points (lower is better)",
                           columns=2, top=0.70, wspace=0.06)
    for ax, (period, name, model) in zip(axes, (
            ("test_2019_2024", "2019 - February 2024", "conditional"), ("since_2026", "Since April 2026", "forecast")),
            strict=True):
        grouped_bars(ax, ["30 days", "60 days", "90 days"],
                     [(label, colour, [report[period][h][m] for h in ("30", "60", "90")]) for m, label, colour in (
                         ("unchanged", "Unchanged", LIGHT_GREY), ("seasonal_change", "Seasonal change", ORANGE),
                         (model, "Model", BLUE))], digits=1)
        ax.set_title(name, loc="left", fontsize=11, color=MUTED)
    axes[0].legend(frameon=False, ncols=3, loc="lower left", bbox_to_anchor=(-0.02, 1.1))
    save(fig, "long_range_error", "Source: reports/long_range.json")


def supply_and_use():
    y = c.read_table("yearly_water").set_index("year").loc[2009:] / 1e6
    loss = (1 - y.loc[2023, "consumption_m3"] / y.loc[2023, "supplied_m3"]) * 100
    fig, ax = new_figure("A lasting gap between supplied water and recorded use",
                         f"Million m³ per year. In 2023 the gap was {loss:.0f}% of the supply")
    for col, label, colour in (("supplied_m3", "Supplied", BLUE), ("consumption_m3", "Recorded use", ORANGE)):
        ax.plot(y.index, y[col], color=colour, lw=2)
        ax.plot(2023, y.loc[2023, col], "o", ms=8, color=colour, mec="white", mew=1.5)
        ax.annotate(f"{label}\n{y.loc[2023, col]:,.0f}", (2023, y.loc[2023, col]), xytext=(9, 0),
                    textcoords="offset points", va="center", fontsize=9.5)
    ax.set_ylim(0, 1250)
    ax.set_xlim(2008.7, 2025)
    ax.set_xticks(range(2009, 2024, 2))
    ax.yaxis.set_major_formatter(lambda v, _: f"{v:,.0f}")
    save(fig, "supply_and_use", IBB)


def districts(table):
    t = table.sort_values("litres_per_person_day")
    names = [n.replace("I", "ı").replace("İ", "i").lower() for n in t["district"]]
    names = [("İ" if n[0] == "i" else n[0].upper()) + n[1:] for n in names]
    fig, ax = new_figure("Water use per person differs more than twofold between districts",
                         "Litres per day, mean of 2021-2023, per registered resident. "
                         "Workplaces, tourists and summer houses raise the value",
                         height=10.5, top=0.92, left=0.17, bottom=0.05)
    ax.barh(names, t["litres_per_person_day"], color=BLUE, height=0.68)
    for y, v in enumerate(t["litres_per_person_day"]):
        ax.text(v + 2, y, f"{v:.0f}", va="center", fontsize=9.5)
    ax.set_xticks([])
    ax.grid(False)
    ax.margins(y=0.01)
    save(fig, "districts", "Source: IBB Open Data Portal (ISKI, TUIK)")


def dam_error(report):
    test, new = report["test_2019_2024"], report["since_2026"]
    fig, axes = new_figure("Next-day forecast of each reservoir",
                           "Mean absolute error of the next-day forecast, percentage points (lower is better)",
                           height=5.4, columns=2, left=0.13, wspace=0.08, top=0.76)
    names = sorted(c.DAMS, key=c.CAPACITY_M3.get)
    for ax, name, data in zip(axes, ("2019 - February 2024", "Since April 2026"), (test, new), strict=True):
        for shift, method, label, colour in (
                (0.2, "unchanged", "Unchanged", LIGHT_GREY), (-0.2, "model", "Model", BLUE)):
            values = [data[dam][method] for dam in names]
            ax.barh([i + shift for i in range(len(names))], values, height=0.36, color=colour, label=label)
            for i, v in enumerate(values):
                ax.text(v + 0.02, i + shift, f"{v:.2f}", va="center", fontsize=8.5)
        ax.set_yticks(range(len(names)), [dam.capitalize() for dam in names])
        ax.set_xticks([])
        ax.grid(False)
        ax.margins(x=0.1)
        ax.set_title(name, loc="left", fontsize=11, color=MUTED)
    axes[0].legend(frameon=False, ncols=2, loc="lower left", bbox_to_anchor=(-0.02, 1.07))
    save(fig, "dam_error", "Source: reports/dam_model.json. Largest reservoir at the top")


def week_ahead(report):
    t = report["since_2026"]
    days = list(t)
    fig, ax = new_figure("A real weather forecast makes the coming week more predictable",
                         "Since April 2026, mean absolute error by days ahead, percentage points (lower is better)",
                         right=0.8)
    for key, label, colour in (("unchanged", "Unchanged", LIGHT_GREY), ("average_weather", "Average weather", ORANGE),
                               ("model", "Weather forecast", BLUE)):
        values = [t[k][key] for k in days]
        ax.plot(days, values, color=colour, lw=2, marker="o", ms=6, mec="white", mew=1)
        ax.annotate(f"{label}  {values[-1]:.1f}", (6, values[-1]), xytext=(10, 0), textcoords="offset points",
                    va="center", fontsize=9.5)
    ax.set_ylim(bottom=0)
    ax.set_xlabel("Days ahead")
    save(fig, "week_ahead", "Source: reports/week_ahead.json. Only weather forecasts issued before the start day")


def explanations(report):
    fig, axes = plt.subplots(1, 2, figsize=(10, 4.4), dpi=150)
    fig.subplots_adjust(top=0.74, left=0.2, right=0.95, bottom=0.12, wspace=0.75)
    fig.text(0.07, 0.94, "What the forecasts depend on", fontsize=14, fontweight="semibold", va="center")
    fig.text(0.07, 0.875, "Mean absolute SHAP value: how far each group of inputs moves the forecast, in points",
             fontsize=10.5, color=MUTED, va="center")
    for ax, (key, name) in zip(axes, (("daily", "Next day"), ("long_range", "30-90 days")), strict=True):
        groups = sorted(report[key]["importance"].items(), key=lambda item: item[1])
        ax.barh([g for g, _ in groups], [v for _, v in groups], color=BLUE, height=0.62)
        for i, (_, v) in enumerate(groups):
            ax.text(v + groups[-1][1] * 0.02, i, f"{v:.2f}", va="center", fontsize=9.5)
        ax.set_xticks([])
        ax.grid(False)
        ax.margins(x=0.12)
        ax.set_title(name, loc="left", fontsize=11, color=MUTED)
    save(fig, "explanations", "Source: reports/explanations.json, days of 2019 - February 2024")


def read_report(name):
    return json.loads((c.REPORTS / f"{name}.json").read_text(encoding="utf-8"))


def main():
    c.FIGURES.mkdir(parents=True, exist_ok=True)
    occupancy_history(c.read_daily())
    daily_error(read_report("daily_model"))
    daily_recent(pd.read_csv(c.REPORTS / "daily_forecasts.csv", parse_dates=["date"], index_col="date"))
    long_range_error(read_report("long_range"))
    supply_and_use()
    districts(pd.read_csv(c.REPORTS / "districts.csv", encoding="utf-8-sig"))
    dam_error(read_report("dam_model"))
    week_ahead(read_report("week_ahead"))
    explanations(read_report("explanations"))
    print("9 figures written")
