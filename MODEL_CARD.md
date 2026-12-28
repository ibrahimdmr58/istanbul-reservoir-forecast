# Model card

## Daily model (next day)

- **Output:** the change in total occupancy until the next day, with an 80% interval. If the last measurement is up to 7 days old, it moves on day by day from there.
- **Method:** gradient boosted trees (scikit-learn), plus two quantile models for the interval.
- **Inputs:** recent occupancy changes, rain, snow, evaporation, temperature and season, all known by the previous evening.
- **Training data:** IBB Open Data and Open-Meteo, August 2000 - 19 February 2024.
- **Selection:** five candidates were compared on 2014-2018. The years after that were used only for testing.

Error by the age of the last measurement. The weather of the days in between is already known, so this is not a forecast for the coming week:

| Days since the measurement | 1 | 2 | 3 | 5 | 7 |
|---|---|---|---|---|---|
| Model, 2019 - Feb 2024 | 0.10 | 0.19 | 0.27 | 0.43 | 0.58 |
| Unchanged | 0.28 | 0.55 | 0.82 | 1.34 | 1.85 |

**Limits**
- The error is about three times higher on rainy days. On 15 October 2026 the occupancy rose by 7 points in one day; the model expected a small part of it.
- The 2026 test uses weather published afterwards. Live errors can be slightly higher; the forecasts recorded every day will show by how much.
- The interval was too narrow in 2026: it covered 66% instead of 80%. The page now adjusts its width by the errors of the last 60 measured days. That gives 77% in 2026 and 81% in 2019-2024. With 60 days instead of 30, a few bad days widen it less; the balance of width and coverage was better in 2014-2018, 2019-2024 and 2026. The idea came after seeing the 2026 result, so 2026 is not a fully independent test of it.

## Week-ahead forecast (1-7 days)

- **Method:** the daily model is applied day after day, with the weather forecast of Open-Meteo for the coming days.
- **Rain:** the mean of two weather models, the default one of Open-Meteo and ECMWF. Compared with the default one alone, the mean error over 1-7 days fell from 0.368 to 0.363 on the DSI series and from 0.806 to 0.779 in 2026. The gain is small and not statistically certain. ECMWF alone was not better in both periods. If ECMWF does not answer, the default model is used alone.
- **Test:** archived weather forecasts, only those issued before the start day. The width of the interval was set on the DSI series (2024-2025) and tested on 2026.

Mean absolute error since April 2026:

| Days ahead | 1 | 2 | 3 | 5 | 7 |
|---|---|---|---|---|---|
| **Model with the weather forecast** | 0.23 | 0.43 | 0.57 | 0.97 | 1.30 |
| Model with average weather | 0.23 | 0.50 | 0.70 | 1.23 | 1.65 |
| Model if the weather were known | 0.22 | 0.42 | 0.54 | 0.92 | 1.18 |
| Unchanged | 0.43 | 0.84 | 1.19 | 2.06 | 2.76 |
| Values inside the 80% interval | 92% | 90% | 89% | 84% | 88% |

**Limits**
- The interval is a little too wide: it covers 84-92% instead of 80%.
- The test year is a single season with much rain. On the DSI series, mostly in dry months, the error at 7 days is 0.51.

## Reservoir model (next day)

- **Output:** the occupancy of each of the ten reservoirs tomorrow, without an interval.
- **Method:** one model trained on all reservoirs together. It uses the inputs of the daily model, with the rain at the weather point closest to the reservoir.
- **Selection:** ten separate models were about as accurate on 2014-2018, but would make the web page several times larger.

| Mean absolute error | 2019 - Feb 2024 | Unchanged | 2026 | Unchanged |
|---|---|---|---|---|
| Ömerli | 0.16 | 0.37 | 0.34 | 0.63 |
| Terkos | 0.15 | 0.29 | 0.20 | 0.38 |
| Büyükçekmece | 0.17 | 0.28 | 0.20 | 0.39 |
| Darlık | 0.12 | 0.33 | 0.27 | 0.48 |
| Sazlıdere | 0.13 | 0.23 | 0.17 | 0.35 |
| Pabuçdere | 0.32 | 0.48 | 0.21 | 0.42 |
| Alibey | 0.20 | 0.34 | 0.58 | 0.82 |
| Kazandere | 0.40 | 0.55 | 0.35 | 0.57 |
| Elmalı | 0.36 | 0.50 | 1.14 | 1.33 |
| Istrancalar | 1.33 | 1.77 | 1.95 | 2.48 |

**Limits**
- Istrancalar and Elmalı are small and can fill or empty within days, so their errors are the largest.
- The 2026 source uses other capacities than the training data for some reservoirs (Pabuçdere: 35 instead of 58.5 million m³).
- Adding up the ten forecasts gives a slightly better city total than the daily model in 2019-2024 (0.096 against 0.103). In 2026, with the rain of the last day still a forecast, averaging the two brought nothing. The page uses the daily model, which has a tested interval.

## Monthly retraining

The tests in this card use models trained on data up to 19 February 2024, so that every later day is a real test.
The page uses models that are retrained on the 28th of each month and also learn from the measurements since April 2026.

- **Effect, measured month by month since June 2026:** next-day error 0.231 with the fixed model, 0.224 with monthly retraining (138 days). For the reservoirs there is no real difference yet (0.547 and 0.547). In 2019-2024 monthly retraining gave 0.101, a model never retrained after 2018 gave 0.106. The gain is small and, in 2026, not statistically certain.
- **Check before use:** the retraining is repeated without the last 30 measured days and scored on them. If its error is more than 10% above that of the fixed model, the page keeps the fixed model.
- **Long-range model:** it is not retrained, because adding the days of 2026 did not lower its error. It does use the weather of each completed year.
- The current values are in `reports/live_models.json`.

## Long-range model (30-90 days)

- **Method:** LightGBM learns how the occupancy changes for a given amount of future rain and evaporation. The weather of every past year is tried in turn; the median is the forecast and the spread gives the interval.
- **Selection:** four candidates were compared on 2010-2018.
- **Live use:** a weather forecast replaces past years for the first 6 days. In 2026 this lowered the 30-day error from 6.6 to 5.5 points; on the DSI series and at 90 days it made no real difference. The table below is without it, because weather forecasts are only archived since 2024.

| | 30 days | 60 days | 90 days |
|---|---|---|---|
| Error, 2019 - Feb 2024 | 3.8 | 6.1 | 9.4 |
| LSTM under the same rules | 5.2 | 9.2 | 11.4 |
| Mean signed error (above 0: too much water) | +0.1 | +1.3 | +3.4 |
| Forecasts that were too high | 57% | 60% | 63% |
| Error, 2026 | 6.5 | 17.2 | 24.9 |
| 2026 values inside the 80% interval | 67% | 48% | 20% |

**Limits**
- In 2026 the seasonal rule was better at 60 and 90 days. Rain between 1 October and 17 December (473 mm) was the highest since 2000.
- Forecasting too much water is the dangerous mistake, and it is the more common one at 60 and 90 days in 2019-2024.
- Its interval was left as it is. In 2019-2024 it covered 75-82%, close to the target, and widening it by season or by recent years did not help in 2026.
- The forecasts of this model and of the week-ahead model are separate and do not meet exactly. For the first week, the week-ahead forecast is the better one.
- 2026 is a single season. Neighbouring days are almost the same, so there are few independent examples.
- A plain tree model was slightly better in 2019-2024 (3.5 / 5.7 / 8.5). It was not chosen, because the choice was made on the earlier period.

## What the forecasts depend on

![SHAP values by group of inputs](reports/figures/explanations.png)

SHAP splits each forecast into the contribution of every input. For the next day, the recent changes matter most, then the rain so far.
At 30-90 days it is the future rain, which nobody knows yet. That is why these forecasts are uncertain.

The largest miss of 2026 was 15 October: the occupancy rose by 7.1 points and the model expected 1.5. It had seen the 67 mm of rain on the day before,
which added 1.4 points, but so much rain is rare in the training data.

## Independent test

The DSI series (May 2024 - December 2025) was never used for training. Mean absolute error:

| | 1 day | 3 days | 30 days | 60 days | 90 days |
|---|---|---|---|---|---|
| Model | 0.19 | 0.27 | 2.4 | 3.9 | 5.1 |
| Unchanged | 0.33 | 0.72 | 8.3 | 17.0 | 25.6 |

January to April are missing, so this mostly tests the season in which the reservoirs fall.

## Scenario model

"What if the weather is like that of year X, with Y% less rain?" is answered by a water balance model with a small tree correction.
It was added because the first model filled the reservoirs even in a winter without rain, so 2026 is not a fully independent test of this choice.
Even with the true weather, the error in 2019-2024 is 4.1 / 7.2 / 10.0 points (first model: 3.0 / 5.7 / 9.0). It was chosen because it behaves sensibly in extreme droughts.

## District groups

39 districts are put into four groups by use per person, growth and the summer effect. The groups are only moderately separate
(silhouette 0.43), so districts near a border could belong to another group.

## Use

Suitable for information, learning and comparison. Not suitable for decisions about water supply.
