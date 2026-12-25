"""Water balance model for the scenarios.

A purely tree-based model gives meaningless answers for droughts that never happened: it lets the
reservoirs rise in a winter without rain. Here a simple balance is learned first: a constant daily
loss, and a gain from rain that depends on the season and on how wet the soil is. Trees only
correct the remaining error.
"""
import lightgbm as lgb
import numpy as np
from scipy.optimize import lsq_linear


def balance_terms(q):
    """All coefficients must be positive; losses enter with a minus sign."""
    winter = (1 + (q["cos1"] + q["cos_target"]) / 2) / 2
    spring = (1 + (q["sin1"] + q["sin_target"]) / 2) / 2
    rain, days = q["future_rain"], q["horizon"]
    return np.column_stack([
        -days,                                             # consumption
        -q["future_et0"],
        rain, rain * winter, rain * spring,
        rain * q["rain90"] / 300,                          # wetter soil, more runoff
        rain ** 2 / days / 10,                             # intense rain
        q["rain30"] * (1 - np.exp(-days / 15)) * winter,   # water still on its way
    ])


class WaterBalance:
    def __init__(self, directions):
        self.directions = directions

    def fit(self, q, change):
        # Full reservoirs spill; the balance is not learned from those rows.
        m = q["level"] + change < 96
        t = balance_terms(q[m])
        scale = t.std(axis=0)
        self.weights = lsq_linear(t / scale, change[m], bounds=(0, np.inf)).x / scale
        self.correction = lgb.LGBMRegressor(
            objective="l2", n_estimators=400, learning_rate=0.05, num_leaves=15,
            min_child_samples=150, subsample=0.7, subsample_freq=1, colsample_bytree=0.8,
            reg_lambda=5, monotone_constraints=self.directions, random_state=0, verbose=-1,
        ).fit(q, change - self.balance(q))
        return self

    def balance(self, q):
        return np.minimum(balance_terms(q) @ self.weights, 100 - q["level"].to_numpy())

    def predict(self, q):
        return self.balance(q) + self.correction.predict(q)
