# Istanbul reservoir forecast

[Live page](https://huggingface.co/spaces/ibrahimdmr58/istanbul-reservoir-forecast) · [Models](https://huggingface.co/ibrahimdmr58/istanbul-reservoir-forecast) · [Dataset](https://huggingface.co/datasets/ibrahimdmr58/istanbul-reservoir-forecast) · [Kaggle](https://www.kaggle.com/datasets/ibrahimdmr/istanbul-reservoir-levels) · [Türkçe](README.tr.md) · [Model card](MODEL_CARD.md) · [Data sources](DATA_SOURCES.md)

Forecasts how full Istanbul's reservoirs will be tomorrow, in the coming week and in 30 to 90 days, using 25 years of open data.
A web page compares each day's forecast with the value that is published afterwards.

![Daily occupancy of Istanbul's reservoirs, 2000-2026](reports/figures/occupancy_history.png)

![Next-day forecasts and measured values](reports/figures/daily_recent.png)

## Results

Mean absolute error in percentage points; lower is better. Every year was predicted by a model trained only on earlier years.
The numbers in this text are from 24 December 2026; `reports/` and the figures are updated every month.

| Test period | Method | 1 day | 30 days | 60 days | 90 days |
|---|---|---|---|---|---|
| 2019 - Feb 2024 | **Model** | **0.10** | **3.8** | **6.1** | **9.4** |
| | Seasonal change | – | 4.7 | 8.1 | 10.9 |
| | Unchanged | 0.28 | 7.4 | 13.8 | 19.0 |
| Apr - Dec 2026 | **Model** | **0.23** | **6.5** | 17.2 | 24.9 |
| | Seasonal change | – | 8.1 | **15.9** | **19.3** |
| | Unchanged | 0.43 | 11.0 | 20.4 | 20.5 |

The 60 and 90-day forecasts failed in 2026: the autumn was the wettest since 2000 and the model did not see it coming.
The [model card](MODEL_CARD.md) explains this and the other limits.

![Long-range error of the model and of two simple rules](reports/figures/long_range_error.png)

The coming week uses a real weather forecast. In 2026 its error at 7 days was 1.3 points, against 1.7 with average weather and 2.8 for "unchanged":

![Error by days ahead](reports/figures/week_ahead.png)

Tomorrow's forecast is also made for each of the ten reservoirs. It beats "unchanged" at all of them, in both periods:

![Error by reservoir](reports/figures/dam_error.png)

## Demo

Open the [live page](https://huggingface.co/spaces/ibrahimdmr58/istanbul-reservoir-forecast), or `demo/index.html` in a browser. There is nothing to install and no server.
The page fetches the latest measurement and weather, then runs the models in the browser.

- If today's measurement is published, it shows that value, the forecast for today and the expected value for tomorrow.
- If not, it shows the last measurement, its forecast and the expected value for today.
- "Forecast performance" compares the forecasts that were recorded in advance with the values published later.
- It also shows the coming seven days, the ten reservoirs one by one, a 90-day outlook, "what if" weather scenarios and water use by district.
- Two buttons at the top switch between Turkish and English and between the light and dark theme.

## Automation

Four GitHub Actions workflows keep the project up to date without anyone running a command:

| Workflow | When | What it does |
|---|---|---|
| [`daily.yml`](.github/workflows/daily.yml) | Every day after the measurement, with backup runs | Records tomorrow's forecast in `data/live/forecast_log.json` before the value is published |
| [`retrain.yml`](.github/workflows/retrain.yml) | 28th of each month, with two backup runs | Downloads the sources, retrains, runs all tests, updates the reports |
| [`publish.yml`](.github/workflows/publish.yml) | After each of these | Copies the page, the models and the clean data to Hugging Face |
| [`kaggle.yml`](.github/workflows/kaggle.yml) | After each retraining | Copies the clean data to a Kaggle dataset, if a Kaggle token is set |

A retrained model is used only if it is not clearly worse than the fixed one on the last 30 measured days, and nothing is published if a data check or a test fails.
The IBB portal does not answer GitHub's servers, so the yearly population file is only updated when the pipeline runs on another computer; no forecast uses it.
On the days since June 2026, retraining every month would have lowered the next-day error from 0.231 to 0.224.

## Pipeline

```
python -m venv .venv
.venv\Scripts\activate          # Linux and macOS: source .venv/bin/activate
pip install -e ".[dev]"
reservoir-forecast run
```

```mermaid
flowchart LR
  download --> clean --> quality[quality checks]
  clean --> daily[daily model] --> chain[1-7 day chain]
  clean --> long[long-range model]
  chain --> dsi[independent DSI test]
  long --> dsi
  daily --> week[7 days with weather forecast]
  long --> week
  week --> web
  clean --> dams[model for each reservoir]
  daily --> explain[SHAP]
  long --> explain
  clean --> districts
  chain --> web[export to web page]
  long --> web
  daily --> live[monthly retraining and check]
  dams --> live
  live --> web
  districts --> web
```

A step runs only if its code or inputs changed. A full run takes two to three minutes.

| Command | What it does |
|---|---|
| `reservoir-forecast run` | Run the steps that are out of date |
| `reservoir-forecast run --force` | Run every step |
| `reservoir-forecast run --refresh` | Download the sources again first |
| `reservoir-forecast run --only chain` | Run one step |
| `reservoir-forecast status` | Show which steps are up to date |
| `reservoir-forecast record` | Store tomorrow's forecast in `data/live/forecast_log.json` before the value is known |

### Docker

```
docker build -t reservoir-forecast .
docker run --rm -p 8080:8080 reservoir-forecast
```

This serves the web page at http://localhost:8080. For the full pipeline:

```
docker build --target pipeline -t reservoir-forecast-pipeline .
docker run --rm reservoir-forecast-pipeline run --force
docker run --rm --entrypoint pytest reservoir-forecast-pipeline
```

`pytest` runs the tests and `ruff check .` the linter. The tests check the data, that no input leaks from the future,
that recorded forecasts are never changed, and that the browser gives the same forecasts as Python.

## Project layout

| Path | Content |
|---|---|
| `src/reservoir_forecast` | The Python package; `pipeline.py` lists the steps |
| `demo` | The web page; `model.js` and `data.js` are generated |
| `data/raw` | Source files, unchanged except for the header names of the weather file |
| `data/processed` | Clean tables: daily series, district use by year and month, supply |
| `data/live` | Forecasts recorded in advance |
| `reports` | Test results, forecasts and figures |
| `tests` | Python and browser tests |

## Licence

The code is under the [MIT licence](LICENSE). The data keeps the licences of its sources, listed in [DATA_SOURCES.md](DATA_SOURCES.md).

This is not an official ISKI service.
