---
license: cc-by-4.0
pretty_name: Istanbul reservoir levels, weather and water use
language:
- en
- tr
task_categories:
- time-series-forecasting
tags:
- time-series
- hydrology
- water
- istanbul
size_categories:
- 1K<n<10K
configs:
- config_name: daily
  default: true
  data_files: istanbul_daily.csv
- config_name: districts_yearly
  data_files: district_yearly.csv
- config_name: districts_monthly_2023
  data_files: district_monthly_2023.csv
- config_name: monthly_supply
  data_files: monthly_supply.csv
- config_name: yearly_water
  data_files: yearly_water.csv
---

# Istanbul reservoir levels, weather and water use

Cleaned tables behind the [Istanbul reservoir forecast](https://github.com/ibrahimdmr58/istanbul-reservoir-forecast)
([live page](https://huggingface.co/spaces/ibrahimdmr58/istanbul-reservoir-forecast)). They are updated automatically every month.

| Table | Content |
|---|---|
| `istanbul_daily.csv` | One row per day since 23 October 2000: occupancy of the ten reservoirs and in total (%), rain at the reservoirs, city water use, temperature, rain, snow and evaporation |
| `district_yearly.csv` | Water use and population by district and year |
| `district_monthly_2023.csv` | Water use by district and month in 2023 |
| `monthly_supply.csv` | Water supplied to the city by month (m³) |
| `yearly_water.csv` | Water used and supplied by year since 1991 (m³) |

## Known limits

- There is no occupancy from 20 February 2024 to 15 April 2026; those days are empty.
- Since April 2026 the occupancy comes from another source, with some missing days and other capacities for some reservoirs (Pabuçdere: 35 instead of 58.5 million m³).
- Rows marked `suspicious` or `old_boundary` should not be compared directly with the others.
- All corrections are listed in [DATA_SOURCES.md](https://github.com/ibrahimdmr58/istanbul-reservoir-forecast/blob/main/DATA_SOURCES.md).

## Sources and licences

- [IBB Open Data Portal](https://data.ibb.gov.tr/), ISKI ([licence](https://data.ibb.gov.tr/license)): "Atıf 4.0 Uluslararası (CC BY 4.0) kapsamında lisanslanan kamu sektörü bilgilerini içerir."
- [dolulukorani.com](https://www.dolulukorani.com/veri) (CC BY 4.0), occupancy since April 2026: "Kaynak: dolulukorani.com (resmi kurum verilerinden derlenmiştir)"
- Weather data by [Open-Meteo.com](https://open-meteo.com/) (CC BY 4.0)

The source data was cleaned, corrected and combined. This is not an official ISKI dataset.
