/* The forecasts, computed in the browser. Gives the same results as chain.py, long_range.py and
   scenarios.py; tests/test_browser_forecast.py compares the two. Days are counted from 1970. */
"use strict";
globalThis.createForecaster = function (M) {
  const MAX_STEPS = 7, MAX_GAP = 20, NEAR_DAYS = 6, STEPS = [10, 20, 30, 40, 50, 60, 70, 80, 90];
  const RAIN_FACTORS = [0.5, 0.6, 0.7, 0.8, 0.9, 1, 1.1, 1.2, 1.3, 1.4, 1.5];
  const toDay = date => { const [y, m, d] = date.slice(0, 10).split("-").map(Number); return Date.UTC(y, m - 1, d) / 864e5; };
  const toDate = day => new Date(day * 864e5).toISOString().slice(0, 10);
  const yearOf = day => new Date(day * 864e5).getUTCFullYear();
  const angle = day => 2 * Math.PI * (day - Date.UTC(yearOf(day), 0, 1) / 864e5 + 1) / 365.25;
  const clip = v => Math.min(100, Math.max(0, v));

  /* ---- trees ---- */
  const decode = (b64, Type) => new Type(Uint8Array.from(atob(b64), c => c.charCodeAt(0)).buffer);
  const loadTrees = m => {
    const root = decode(m.root, Uint32Array), feature = decode(m.feature, Int8Array),
      value = decode(m.value, Float64Array), left = decode(m.left, Uint32Array), right = decode(m.right, Uint32Array);
    return x => {
      let total = m.base;
      for (let i of root) {
        while (feature[i] >= 0) i = x[feature[i]] <= value[i] ? left[i] : right[i];
        total += value[i];
      }
      return total;
    };
  };
  const daily = { model: loadTrees(M.daily.model), low: loadTrees(M.daily.low), high: loadTrees(M.daily.high) };
  const damModel = loadTrees(M.dams.model);
  const conditional = loadTrees(M.long_range.conditional), correction = loadTrees(M.long_range.correction);

  /* ---- weather: archive plus live ---- */
  const weather = new Map();
  const firstDay = toDay(M.weather.first_day);
  M.weather.rain.forEach((rain, i) => weather.set(firstDay + i, { rain: rain / 1000, et0: M.weather.et0[i] / 1000 }));
  const addWeather = days => { for (const [date, w] of Object.entries(days)) weather.set(toDay(date), w); };
  /** Total over n days ending on `last`; NaN if a single day is missing. */
  const total = (field, last, n) => {
    let sum = 0;
    for (let day = last - n + 1; day <= last; day++) sum += weather.get(day)?.[field] ?? NaN;
    return sum;
  };

  /* ---- 1-7 days ahead ---- */
  /** Measured levels; short gaps are filled linearly between the neighbouring measurements. */
  const levelsUpTo = (series, base) => {
    const levels = new Map();
    let previous = null;
    const days = Object.keys(series).map(toDay).filter(d => d <= base && d > base - 30).sort((a, b) => a - b);
    for (const day of days) {
      const value = series[toDate(day)];
      if (previous && day - previous.day <= MAX_GAP)
        for (let d = previous.day + 1; d < day; d++)
          levels.set(d, previous.value + (value - previous.value) * (d - previous.day) / (day - previous.day));
      levels.set(day, value);
      previous = { day, value };
    }
    return levels;
  };

  /** Inputs for one target day, from the levels and weather up to the day before. */
  const dayFeatures = (levels, day, rain = "rain") => {
    const L = k => levels.get(day - k) ?? NaN;
    const f = { level: L(1), change_mean7: (L(1) - L(8)) / 7 };
    for (let k = 1; k <= 7; k++) f[`change_${k}`] = L(k) - L(k + 1);
    for (let k = 1; k <= 5; k++) f[`rain_${k}`] = total(rain, day - k, 1);
    for (const n of [7, 14, 30, 90]) f[`rain_sum${n}`] = total(rain, day - 1, n);
    f.snow_sum7 = total("snow", day - 1, 7);
    f.et0_1 = total("et0", day - 1, 1);
    f.temp_1 = total("temp", day - 1, 1);
    f.season_sin = Math.sin(angle(day)); f.season_cos = Math.cos(angle(day));
    return f;
  };

  /** One reservoir, day by day; uses the rain at its nearest weather point. */
  function forecastDam(dam, series, baseDate, targetDate) {
    const base = toDay(baseDate), target = toDay(targetDate);
    if (series[baseDate] == null || target <= base || target - base > MAX_STEPS) return null;
    const levels = levelsUpTo(series, base);
    for (let day = base + 1; day <= target; day++) {
      const f = { ...dayFeatures(levels, day, `rain${dam.point}`), capacity: dam.capacity };
      const x = M.dams.columns.map(name => f[name]);
      if (!x.every(Number.isFinite)) return null;
      levels.set(day, clip(f.level + damModel(x)));
    }
    return levels.get(target);
  }

  /** Step day by day from the last measurement; stops where an input is missing. */
  function chain(series, base, steps) {
    const levels = levelsUpTo(series, base), result = [];
    let below = 0, above = 0;
    for (let day = base + 1; day <= base + steps; day++) {
      const f = dayFeatures(levels, day);
      const x = M.daily.columns.map(name => f[name]);
      if (!x.every(Number.isFinite)) break;
      const middle = daily.model(x);
      below += Math.max(middle - daily.low(x) + M.daily.margin, 0);
      above += Math.max(daily.high(x) + M.daily.margin - middle, 0);
      const forecast = clip(f.level + middle);
      levels.set(day, forecast);
      result.push({ date: toDate(day), forecast, below, above, steps: day - base });
    }
    return result;
  }
  const withInterval = ({ date, forecast, below, above, steps }, scale) =>
    ({ date, forecast, low: clip(forecast - scale[steps] * below), high: clip(forecast + scale[steps] * above), steps });

  /** Forecast one day, up to 7 days after the last measurement. Null if it cannot be computed. */
  function forecastDay(series, baseDate, targetDate) {
    const base = toDay(baseDate), steps = toDay(targetDate) - base;
    if (series[baseDate] == null || steps < 1 || steps > MAX_STEPS) return null;
    const last = chain(series, base, steps)[steps - 1];
    return last ? withInterval(last, M.daily.scale) : null;
  }

  /** The seven days after the last measurement, with the weather forecast for the coming days. */
  const forecastWeek = (series, baseDate) =>
    chain(series, toDay(baseDate), MAX_STEPS).map(day => withInterval(day, M.week.scale));

  /** How much wider the interval must be, judged by the last errors: rolling_scale() in daily_model.py. */
  const errorRatio = ({ actual, forecast, low, high }) =>
    Math.max((forecast - actual) / Math.max(forecast - low, 0.01), (actual - forecast) / Math.max(high - forecast, 0.01));
  const rollingScale = ratios => {
    if (ratios.length < 15) return 1;
    const last = ratios.slice(-30).sort((a, b) => a - b);
    return last[Math.ceil(0.8 * (1 + 1 / 30) * (last.length - 1) - 1e-9)];
  };
  const scaleInterval = (f, scale) =>
    ({ ...f, low: clip(f.forecast - scale * (f.forecast - f.low)), high: clip(f.forecast + scale * (f.high - f.forecast)) });

  /* ---- 90 days and scenarios ---- */
  const quantile = (values, q) => {
    const s = [...values].sort((a, b) => a - b), k = (s.length - 1) * q, i = Math.floor(k);
    return s[i] + (k - i) * ((s[i + 1] ?? s[i]) - s[i]);
  };
  function forecastLongRange(series, baseDate) {
    const base = toDay(baseDate), level = series[baseDate];
    let monthAgo = null; // carried forward over short gaps, as in build_state()
    for (let k = 30; k <= 35 && monthAgo == null; k++) monthAgo = series[toDate(base - k)];
    const state = { level, change30: level - monthAgo, rain30: total("rain", base, 30), rain90: total("rain", base, 90),
      sin1: Math.sin(angle(base)), cos1: Math.cos(angle(base)) };
    if (monthAgo == null || !Object.values(state).every(Number.isFinite)) return null;
    const input = (h, rain, et0) => ({ ...state, horizon: h, future_rain: rain, future_et0: et0,
      sin_target: Math.sin(angle(base + h)), cos_target: Math.cos(angle(base + h)) });
    const toArray = q => M.long_range.columns.map(name => q[name]);
    const waterBalance = q => {
      const winter = (1 + (q.cos1 + q.cos_target) / 2) / 2, spring = (1 + (q.sin1 + q.sin_target) / 2) / 2;
      const rain = q.future_rain, days = q.horizon;
      const terms = [-days, -q.future_et0, rain, rain * winter, rain * spring, rain * q.rain90 / 300,
        rain * rain / days / 10, q.rain30 * (1 - Math.exp(-days / 15)) * winter];
      const change = terms.reduce((sum, t, i) => sum + t * M.long_range.weights[i], 0);
      return Math.min(change, 100 - q.level) + correction(toArray(q));
    };
    const [year, month, dayOfMonth] = baseDate.split("-").map(Number);
    // The weather forecast covers the first days; past years are used for the rest.
    const near = [total("rain", base + NEAR_DAYS, NEAR_DAYS), total("et0", base + NEAR_DAYS, NEAR_DAYS)];
    const nearIsKnown = near.every(Number.isFinite);
    const windowInYear = (y, h, skip = 0) => {
      const start = Date.UTC(y, month - 1, month === 2 && dayOfMonth === 29 ? 28 : dayOfMonth) / 864e5;
      return [total("rain", start + h, h - skip), total("et0", start + h, h - skip)];
    };
    const years = Array.from({ length: year - 2001 }, (_, i) => 2001 + i);
    const margins = [0, M.long_range.margin[30], M.long_range.margin[60], M.long_range.margin[90]];
    const marginAt = h => { const i = Math.min(2, Math.floor(h / 30)); return margins[i] + (margins[i + 1] - margins[i]) * (h - 30 * i) / 30; };
    const path = STEPS.map(h => {
      const members = years.map(y => windowInYear(y, h, nearIsKnown ? NEAR_DAYS : 0)).filter(w => w.every(Number.isFinite))
        .map(w => nearIsKnown ? w.map((v, i) => v + near[i]) : w)
        .map(w => clip(level + conditional(toArray(input(h, ...w)))));
      return { days: h, date: toDate(base + h), forecast: quantile(members, 0.5),
        low: clip(quantile(members, 0.1) - marginAt(h)), high: clip(quantile(members, 0.9) + marginAt(h)) };
    });
    const scenarios = { years: [], factors: RAIN_FACTORS, steps: STEPS, values: [] };
    for (const y of years) {
      const windows = STEPS.map(h => windowInYear(y, h));
      if (!windows.flat().every(Number.isFinite)) continue;
      scenarios.years.push({ year: y, rain_mm: Math.round(windows[8][0]) });
      scenarios.values.push(RAIN_FACTORS.map(factor => STEPS.map((h, i) =>
        clip(level + waterBalance(input(h, windows[i][0] * factor, windows[i][1]))))));
    }
    return { base_date: baseDate, base_value: level, path, scenarios };
  }
  return { forecastDay, forecastWeek, forecastDam, errorRatio, rollingScale, scaleInterval, forecastLongRange, addWeather, toDay, toDate, MAX_STEPS };
};
