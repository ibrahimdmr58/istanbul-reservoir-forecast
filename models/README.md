---
license: mit
library_name: sklearn
pipeline_tag: time-series-forecasting
language:
- en
- tr
tags:
- time-series
- gradient-boosting
- lightgbm
- hydrology
- water
- istanbul
datasets:
- ibrahimdmr58/istanbul-reservoir-forecast
---

# Istanbul reservoir forecast: trained models

Models that forecast how full Istanbul's ten water reservoirs will be: tomorrow, in the coming week and in 30 to 90 days.
They are gradient boosted trees trained on 25 years of open occupancy and weather data.

[Live page](https://huggingface.co/spaces/ibrahimdmr58/istanbul-reservoir-forecast) ·
[Code](https://github.com/ibrahimdmr58/istanbul-reservoir-forecast) ·
[Full model card](https://github.com/ibrahimdmr58/istanbul-reservoir-forecast/blob/main/MODEL_CARD.md) ·
[Data](https://huggingface.co/datasets/ibrahimdmr58/istanbul-reservoir-forecast)

## Files

| File | Forecast | Trained on data until |
|---|---|---|
| `daily_live.joblib` | Change of the total by tomorrow, with an 80% interval | the last monthly retraining |
| `dams_live.joblib` | Change of each reservoir by tomorrow | the last monthly retraining |
| `long_range.joblib` | Total in 30, 60 and 90 days, and the scenario model | 19 February 2024 |
| `daily.joblib`, `dams.joblib` | The versions used for the tests below | 19 February 2024 |

The files are updated automatically after each retraining.

## Results

Mean absolute error in percentage points, as of 28 December 2026. "Unchanged" assumes that the level stays the same.

| Test period | Method | 1 day | 30 days | 60 days | 90 days |
|---|---|---|---|---|---|
| 2019 - Feb 2024 | **Model** | 0.10 | 3.7 | 6.1 | 9.3 |
| | Unchanged | 0.28 | 7.4 | 13.8 | 19.0 |
| Apr - Dec 2026 | **Model** | 0.22 | 6.8 | 17.1 | 25.9 |
| | Unchanged | 0.43 | 11.1 | 20.5 | 21.5 |

The 60 and 90-day forecasts failed in the very wet autumn of 2026; at 90 days they were worse than "unchanged".

## Use

Needs Python 3.12 or newer.

```
pip install huggingface_hub "istanbul-reservoir-forecast @ git+https://github.com/ibrahimdmr58/istanbul-reservoir-forecast"
```

```python
from datetime import date, timedelta

import joblib
from huggingface_hub import hf_hub_download
from reservoir_forecast.record import forecast_days, input_table, latest_measurement, live_weather, measurement_history

package = joblib.load(hf_hub_download("ibrahimdmr58/istanbul-reservoir-forecast", "daily_live.joblib"))
last = latest_measurement()
table = input_table(measurement_history() | {last["date"]: last["value"]}, live_weather())
tomorrow = date.fromisoformat(last["date"]) + timedelta(days=1)
print(forecast_days(package, table, [tomorrow]))
```

The interval printed here is the one the model gives; the live page also adjusts its width by the errors of the last 60 measured days.
Joblib files can run code when they are loaded, so load them only from a source you trust.

## Limits

- The error is about three times higher on rainy days.
- Suitable for information, learning and comparison. Not suitable for decisions about water supply.
- This is not an official service of ISKI, the Istanbul water authority.

Training data: IBB Open Data Portal (ISKI), dolulukorani.com (CC BY 4.0) and [Open-Meteo.com](https://open-meteo.com/) (CC BY 4.0).
