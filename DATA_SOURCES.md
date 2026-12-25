# Data sources

Open-Meteo, dolulukorani.com and the IBB tables read through its API are downloaded again every month; days a source no longer offers are kept.
First download: 24 December 2026

## IBB Open Data Portal

Published by ISKI (population: IBB, from TUIK MEDAS).
Licence: [Istanbul Metropolitan Municipality Open Data Licence](https://data.ibb.gov.tr/license).
Attribution required by the licence: "Atıf 4.0 Uluslararası (CC BY 4.0) kapsamında lisanslanan kamu sektörü bilgilerini içerir."

| File in `data/raw` | Dataset | Use |
|---|---|---|
| İstanbul Barajları Günlük Doluluk Oranları.csv | [link](https://data.ibb.gov.tr/dataset/istanbul-barajlari-gunluk-doluluk-oranlari) | Occupancy of each reservoir and in total, 2000 - February 2024 |
| Baraj Doluluk Oranı.csv | [link](https://data.ibb.gov.tr/dataset/istanbul-dam-occupany-rates-data) | Cross-check; value of 25 December 2007 |
| İstanbul Barajlarına Düşen Yağış Ve Günlük.csv | [link](https://data.ibb.gov.tr/dataset/istanbul-barajlarina-dusen-gunluk-toplam-yagis-miktari) | Rain at the reservoirs and daily use, 2011 - February 2024 |
| İstanbul'a Verilen Temiz Su Miktarları.csv | [link](https://data.ibb.gov.tr/dataset/istanbul-a-verilen-temiz-su-miktarlari) | Monthly supply |
| İstanbul Bölgelere Verilen Su Miktarları.csv | [link](https://data.ibb.gov.tr/dataset/istanbul-bolgelere-verilen-temiz-su-miktarlari) | Not used; identical to the file above |
| 1991 Yılından İtibaren İstanbul Yıllık Su.csv | [link](https://data.ibb.gov.tr/dataset/istanbul-yillik-su-tuketimi-verileri) | Yearly use |
| İlçe Bazında Su Tüketim Miktarı (3 files) | [link](https://data.ibb.gov.tr/dataset/ilce-bazinda-su-tuketim-miktari) | Use by district |
| İstanbul Barajları Maksimum Biriktirme Hacimleri.csv | [link](https://data.ibb.gov.tr/dataset/istanbul-barajlari-maksimum-biriktirme-hacimleri) | Weights for the mean |
| ibb_population.csv | [link](https://data.ibb.gov.tr/dataset/nufus-bilgileri) | Population by district; used only for water use per person |
| ibb_melen_yesilcay_yearly.csv | [link](https://data.ibb.gov.tr/dataset/melen-ve-yesilcay-regulatorlerinden-alinan-su-miktarlari) | Downloaded, not used; yearly only |

The weather points were placed with the [reservoir locations](https://data.ibb.gov.tr/dataset/istanbul-barajlari-konum-bilgileri).

## Open-Meteo

`open_meteo_daily.csv`: [Historical Weather API](https://open-meteo.com/en/docs/historical-weather-api), five points, daily.
`open_meteo_past_forecasts.csv`: [Previous Runs API](https://open-meteo.com/en/docs/previous-runs-api), weather forecasts issued 1-7 days before each day, since 20 January 2024.
Data licence: [CC BY 4.0](https://open-meteo.com/en/licence). The free API is [for non-commercial use](https://open-meteo.com/en/terms).
Attribution: Weather data by [Open-Meteo.com](https://open-meteo.com/).

## dolulukorani.com

`dolulukorani_istanbul_history.json`: [open API](https://www.dolulukorani.com/veri), from 16 April 2026.
`dolulukorani_dams_history.json`: the same source for each of the ten reservoirs.
Licence: CC BY 4.0. Attribution: "Kaynak: dolulukorani.com (resmi kurum verilerinden derlenmiştir)".
Its `dsi_official` series holds the DSI values for Istanbul (453 days since 15 May 2024).
It is not an official source; the original data belongs to ISKI. Past values have one decimal and some days are missing.

# Corrections

| Problem | Solution |
|---|---|
| 1 April - 8 August 2023: 130 rows on a 0-100 scale, day and month swapped on the first 12 days of a month | Dates and scale repaired; the code stops if the days are not consecutive |
| 25 December 2007: impossible jump at every reservoir | Reservoir values left empty, total taken from the other file |
| Monthly supply in thousand m³ for 2009-2019, in m³ afterwards | All converted to m³ |
| December 2019 missing from the monthly supply | Sum of the daily records, marked in the `source` column |
| Districts 2000-2004 add up to about a fifth of the city | Not used |
| Districts 2015: two files disagree | The newer file is used |
| District borders were different before 2009 | Marked `old_boundary` |
| Extreme years in some districts | Kept, marked `suspicious` |

# Open questions

- Alibey shows 0% on 210 days between 2000 and 2008. The days are consecutive and mostly in droughts, so they were accepted as real, but this is not verified.
- No daily ISKI series was found for 20 February 2024 - 15 April 2026, so those days are empty in the main table. The DSI series for the same period is used only for testing: it is 0.2 points lower on average and lacks January-April and many weekends.
- The 2015-2022 district totals differ from the city total (15% lower in 2015, equal in 2020) for unknown reasons. District growth is therefore based on each district's share of the city.
