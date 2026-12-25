"""Test an LSTM on the same years and under the same rules as the long-range model.

For comparison only, not part of the pipeline:
    pip install -e ".[lstm]" && python -m reservoir_forecast.lstm_benchmark
"""
import json

import numpy as np
import pandas as pd
import torch
from torch import nn

from . import config as c
from .long_range import HORIZONS, SELECTION_YEARS, TEST_YEARS

WEEKS = 26    # input: a summary of the last 26 weeks
REPEATS = 3   # mean over different random starts
EPOCHS = 25


class Network(nn.Module):
    def __init__(self, inputs):
        super().__init__()
        self.lstm = nn.LSTM(inputs, 32, batch_first=True)
        self.head = nn.Sequential(nn.Dropout(0.2), nn.Linear(32, len(HORIZONS)))

    def forward(self, x):
        return self.head(self.lstm(x)[0][:, -1])


def sequences(g):
    """A backward-looking weekly sequence for each day."""
    angle = 2 * np.pi * g.index.day_of_year / 365.25
    w = pd.DataFrame({
        "level": g["occupancy_total"],
        "change": g["occupancy_total"].diff(7),
        "rain": g["precip_mm"].rolling(7).sum(),
        "et0": g["et0_mm"].rolling(7).sum(),
        "temp": g["temp_mean_c"].rolling(7).mean(),
        "sin": np.sin(angle), "cos": np.cos(angle),
    })
    return np.stack([w.shift(7 * k).to_numpy() for k in range(WEEKS - 1, -1, -1)], axis=1).astype("float32")


def fit_predict(x_train, y_train, x_test, seed):
    torch.manual_seed(seed)
    mean, std = x_train.mean((0, 1)), x_train.std((0, 1))
    y_mean, y_std = np.nanmean(y_train, 0), np.nanstd(y_train, 0)
    x = torch.tensor((x_train - mean) / std)
    y = torch.tensor(((y_train - y_mean) / y_std).astype("float32"))
    network = Network(x.shape[2])
    optimizer = torch.optim.Adam(network.parameters(), 3e-3, weight_decay=1e-4)
    for _ in range(EPOCHS):
        for batch in torch.randperm(len(x)).split(128):
            loss = (network(x[batch]) - y[batch]).abs().mean()
            optimizer.zero_grad()
            loss.backward()
            optimizer.step()
    network.eval()
    with torch.no_grad():
        return network(torch.tensor((x_test - mean) / std)).numpy() * y_std + y_mean


def main():
    g = c.read_daily().loc[:c.LAST_IBB_DAY]
    s = g["occupancy_total"]
    x = sequences(g)
    y = np.stack([(s.shift(-h) - s).to_numpy() for h in HORIZONS], axis=1)
    complete = ~np.isnan(x).any((1, 2))
    parts = []
    for year in [*SELECTION_YEARS, *TEST_YEARS]:
        # The target of the longest horizon must also lie before the start of the year.
        train = complete & (g.index + pd.Timedelta(days=max(HORIZONS)) < pd.Timestamp(year, 1, 1))
        test = complete & (g.index.year == year)
        p = np.mean([fit_predict(x[train][::3], y[train][::3], x[test], k) for k in range(REPEATS)], axis=0)
        for i, h in enumerate(HORIZONS):
            error = np.abs(np.clip(s[test].to_numpy() + p[:, i], 0, 100) - s.shift(-h)[test].to_numpy())
            parts.append(pd.DataFrame({"year": year, "horizon": h, "error": error}).dropna())
    t = pd.concat(parts)
    result = {name: t[t["year"].isin(years)].groupby("horizon")["error"].mean().round(2).to_dict()
              for name, years in (("selection_2010_2018", SELECTION_YEARS), ("test_2019_2024", TEST_YEARS))}
    print(result)
    (c.REPORTS / "lstm_benchmark.json").write_text(json.dumps(result, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
