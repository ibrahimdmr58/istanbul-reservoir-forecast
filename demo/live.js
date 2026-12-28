/* Fetch the latest measurement and weather, and decide what the page shows. No server needed. */
"use strict";
(() => {
  const OCCUPANCY = "https://www.dolulukorani.com/api/v1/provinces/istanbul";
  const DAMS = "https://www.dolulukorani.com/api/v1/dams";
  const WEATHER = "https://api.open-meteo.com/v1/forecast";
  const SECOND_MODEL = "ecmwf_ifs025";
  const STORE = "istanbul-reservoir-forecast";
  const isPercentage = v => typeof v === "number" && v >= 0 && v <= 100;
  // Turkish time, whatever the visitor's time zone is.
  const turkishTime = ms => new Date(ms + 3 * 36e5).toISOString();
  const todayInTurkey = () => turkishTime(Date.now()).slice(0, 10);

  async function getJson(url) {
    const response = await fetch(url, { cache: "no-store", signal: AbortSignal.timeout(20000) });
    if (!response.ok) throw new Error(`${new URL(url).host}: ${response.status}`);
    return response.json();
  }
  async function fetchLatest() {
    const v = await getJson(OCCUPANCY), ms = Date.parse(v.measuredAt);
    if (!isPercentage(v.fillRate) || Number.isNaN(ms)) throw new Error("Unexpected measurement");
    const time = turkishTime(ms);
    return { date: time.slice(0, 10), time: time.slice(11, 16), value: v.fillRate,
      dams: Object.fromEntries((v.dams ?? []).filter(d => isPercentage(d.fillRate)).map(d => [d.id, d.fillRate])) };
  }
  async function fetchHistory(url = OCCUPANCY + "/history?days=all") {
    const { data } = await getJson(url);
    return Object.fromEntries(data
      .filter(d => isPercentage(d.fill_rate) && /^\d{4}-\d\d-\d\d$/.test(d.date)).map(d => [d.date, d.fill_rate]));
  }
  /** The last 92 days, today and the forecast for a week: mean of the five points, and rain0-rain4 for each point.
      Rain is the mean of two weather models; if the second one does not answer, the first is used alone. */
  async function fetchWeather(points) {
    const fields = { rain: "precipitation_sum", et0: "et0_fao_evapotranspiration", snow: "snowfall_sum", temp: "temperature_2m_mean" };
    const load = options => getJson(`${WEATHER}?${new URLSearchParams({ latitude: points.map(p => p[0]).join(),
      longitude: points.map(p => p[1]).join(), past_days: 92, forecast_days: 8, timezone: "Europe/Istanbul", ...options })}`);
    const [data, second] = await Promise.all([load({ daily: Object.values(fields).join() }),
      load({ daily: fields.rain, models: SECOND_MODEL }).catch(error => { console.warn(error); return null; })]);
    data.forEach((point, k) => {
      const other = second?.[k]?.daily, days = new Map(other?.time.map((date, i) => [date, other[fields.rain][i]]));
      point.daily[fields.rain] = point.daily[fields.rain].map((rain, i) => {
        const known = [rain, days.get(point.daily.time[i])].filter(v => typeof v === "number")
          .map(v => Math.max(0, v)); // ECMWF can give -0.2 mm
        return known.length ? known.reduce((a, b) => a + b) / known.length : null;
      });
    });
    const result = {};
    data[0].daily.time.forEach((date, i) => {
      const day = {};
      for (const name in fields) {
        const values = data.map(p => p.daily[fields[name]][i]).filter(v => typeof v === "number");
        if (values.length) day[name] = values.reduce((a, b) => a + b) / values.length;
      }
      data.forEach((p, k) => {
        const rain = p.daily.precipitation_sum[i];
        if (typeof rain === "number") day[`rain${k}`] = rain;
      });
      result[date] = day;
    });
    return result;
  }

  const readStore = () => { try { return JSON.parse(localStorage.getItem(STORE)) || {}; } catch { return {}; } };
  const writeStore = s => { try { localStorage.setItem(STORE, JSON.stringify(s)); } catch { /* private window */ } };

  globalThis.loadPageData = async (site, model) => {
    const today = todayInTurkey();
    const [latest, history, weather] = await Promise.allSettled([fetchLatest(), fetchHistory(), fetchWeather(model.weather_points)]);
    for (const r of [latest, history, weather]) if (r.status === "rejected") console.warn(r.reason);

    // Two-decimal values seen earlier are preferred to the rounded history of the source.
    const series = { ...(history.value ?? {}) };
    for (const d of site.days) if (d.actual != null) series[d.date] = d.actual;
    const store = readStore();
    store.measurements ??= {}; store.forecasts ??= {};
    Object.assign(series, store.measurements);
    if (latest.value) series[latest.value.date] = store.measurements[latest.value.date] = latest.value.value;

    const forecaster = createForecaster(model);
    const daysBetween = (a, b) => forecaster.toDay(b) - forecaster.toDay(a);
    if (weather.value) forecaster.addWeather(weather.value);
    const measured = Object.keys(series).filter(date => date <= today).sort();
    const lastDate = measured.at(-1);
    const target = lastDate === today ? forecaster.toDate(forecaster.toDay(today) + 1) : today;

    // A saved forecast comes first; otherwise compute it from the last measurement before the day.
    const saved = Object.fromEntries(site.days.filter(d => d.forecast != null).map(d => [d.date, d]));
    const forecastFor = (date, base) => {
      if (saved[date] && daysBetween(base, date) === 1) return saved[date];
      if (store.forecasts[date]?.base === base) return store.forecasts[date];
      return forecaster.forecastDay(series, base, date);
    };
    const expected = forecastFor(target, lastDate);
    if (expected) store.forecasts[target] = { forecast: expected.forecast, low: expected.low, high: expected.high, base: lastDate };
    writeStore(store);
    const dams = loadDams(model, forecaster, latest.value, target).catch(error => { console.warn(error); return null; });

    // Saved intervals are as the model gives them; their width is adjusted by the errors before that day.
    const ratios = [];
    const adjust = (f, base, date) => daysBetween(base, date) === 1 ? forecaster.scaleInterval(f, forecaster.rollingScale(ratios)) : f;
    const days = measured.map((date, i) => {
      const actual = series[date], f = i ? forecastFor(date, measured[i - 1]) : null;
      if (!f) return { date, actual, forecast: null };
      const { forecast, low, high } = adjust(f, measured[i - 1], date);
      // Set only for a forecast that was recorded before the measurement was published.
      const recordedAt = f === saved[date] ? f.recorded_at : null;
      if (daysBetween(measured[i - 1], date) === 1) ratios.push(forecaster.errorRatio({ ...f, actual }));
      return { date, actual, forecast, low, high, recordedAt };
    });
    const last = days.at(-1);
    const next = expected && adjust(expected, lastDate, target);
    if (next) days.push({ date: target, actual: null, forecast: next.forecast, low: next.low, high: next.high,
      recordedAt: expected === saved[target] ? expected.recorded_at : null });
    // The first day of the week is the expected value shown at the top.
    const week = !next ? [] : forecaster.forecastWeek(series, lastDate).filter(d => d.date >= target)
      .map(d => ({ ...d, ...(d.date === target ? { forecast: next.forecast, low: next.low, high: next.high } : {}), actual: null, rain: weather.value?.[d.date]?.rain }));

    if (latest.value) watch(latest.value, today);
    return {
      today, days, week, last, target, expected: next,
      live: !!latest.value, time: latest.value?.date === lastDate ? latest.value.time : null,
      // Why there is no forecast, if there is none.
      delay: daysBetween(lastDate, target), tooOld: daysBetween(lastDate, target) > forecaster.MAX_STEPS,
      dams, longRange: forecaster.forecastLongRange(series, lastDate) ?? site.long_range,
    };
  };

  /** The ten reservoirs. Their histories are fetched once per new measurement, then kept in the browser. */
  async function loadDams(model, forecaster, latest, target) {
    if (!latest) return null;
    const list = model.dams.list, saved = readStore().dams ?? {};
    let histories = saved.date === latest.date ? saved.histories : null;
    if (!histories) {
      const all = await Promise.all(list.map(d => fetchHistory(`${DAMS}/${d.api_id}/history?days=45`)));
      histories = Object.fromEntries(list.map((d, i) => [d.id, all[i]]));
    }
    // As for the total, the first forecast shown for a day is the one that is compared later.
    const forecasts = saved.forecasts ?? {};
    const rows = list.map(dam => {
      const series = histories[dam.id];
      if (latest.dams[dam.api_id] != null) series[latest.date] = latest.dams[dam.api_id];
      const dates = Object.keys(series).filter(date => date <= latest.date).sort(), last = dates.at(-1), previous = dates.at(-2);
      const forecastFor = (date, base) => {
        const key = `${dam.id} ${date} ${base}`;
        return forecasts[key] ??= forecaster.forecastDam(dam, series, base, date);
      };
      return { ...dam, date: last, actual: series[last], forecast: previous ? forecastFor(last, previous) : null,
        expected: last ? forecastFor(target, last) : null };
    });
    // Only the forecasts that can still be compared are kept.
    const recent = Object.fromEntries(Object.entries(forecasts).filter(([key, v]) => v != null && key.split(" ")[1] >= latest.date));
    writeStore({ ...readStore(), dams: { date: latest.date, histories, forecasts: recent } });
    return { rows, date: latest.date, target };
  }

  /** Reload the page when a new measurement arrives or the day changes. */
  function watch(first, today) {
    let lastCheck = Date.now();
    const check = async () => {
      if (document.hidden || Date.now() - lastCheck < 29 * 6e4) return;
      lastCheck = Date.now();
      try {
        const now = await fetchLatest();
        if (now.date !== first.date || now.value !== first.value || todayInTurkey() !== today) location.reload();
      } catch { /* tried again at the next check */ }
    };
    setInterval(check, 30 * 6e4);
    document.addEventListener("visibilitychange", check);
  }
})();
