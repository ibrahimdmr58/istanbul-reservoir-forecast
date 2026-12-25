/* Render the page. The texts are in texts.js; everything is written again when the language changes. */
"use strict";
const $ = id => document.getElementById(id);
const number = (x, digits = 2) => text.number(x.toFixed(digits));
const percent = (x, digits = 2) => text.percent(number(x, digits));
const parts = date => date.slice(0, 10).split("-").map(Number);
const dayMonth = date => { const [, m, d] = parts(date); return `${d} ${text.months[m - 1]}`; };
const fullDate = date => `${dayMonth(date)} ${parts(date)[0]}`;
const dayIndex = date => { const [y, m, d] = parts(date); return Date.UTC(y, m - 1, d) / 864e5; };
const dateAt = index => new Date(index * 864e5).toISOString();
const difference = d => Math.abs(d.forecast - d.actual);
const clamp = (i, length) => Math.max(0, Math.min(length - 1, i));

// Text goes through textContent, so data from outside is never interpreted as HTML.
const add = (parent, tag, content, attributes = {}) => {
  const e = document.createElement(tag);
  if (content != null) e.textContent = content;
  for (const k in attributes) e.setAttribute(k, attributes[k]);
  return parent.appendChild(e);
};
const addSvg = (parent, tag, attributes, content) => {
  const e = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const k in attributes) e.setAttribute(k, attributes[k]);
  if (content != null) e.textContent = content;
  parent?.appendChild(e);
  return e;
};
const addRow = (body, cells) => {
  const row = add(body, "tr");
  cells.forEach((content, i) => add(row, i ? "td" : "th", content, i ? {} : { scope: "row" }));
};

/** Runs `write` now and again after each change of language. */
const inEachLanguage = write => { write(); document.addEventListener("languageswitch", write); };

loadPageData(SITE_DATA, MODEL).then(render).catch(error => {
  console.error(error);
  inEachLanguage(() => { $("status").textContent = text.loadError; });
});

function render(page) {
  const historyDays = [...page.days, ...page.week.slice(1)];
  inEachLanguage(() => {
    renderOverview(page);
    renderWeek(page.week);
    renderRecord(page.days);
    renderTables(page);
  });
  page.dams.then(dams => inEachLanguage(() => renderDams(dams)));
  const charts = [createHistoryChart(historyDays)];
  if (page.longRange) charts.push(createLongRange(page.longRange));
  else $("long-range").hidden = true;
  charts.push(createDistricts(MODEL.districts));
  charts.forEach(inEachLanguage);

  let width = $("chart").clientWidth;
  new ResizeObserver(() => {
    if ($("chart").clientWidth === width) return;
    width = $("chart").clientWidth;
    charts.forEach(draw => draw());
  }).observe($("chart"));
}

/* ---- last measurement and expected value ---- */
function renderOverview({ today, last, target, expected, live, time, delay, tooOld }) {
  const label = date => (text.nearDays[dayIndex(date) - dayIndex(today)] ?? "") + dayMonth(date);
  $("status").textContent = !live ? text.offline(fullDate(last.date)) : last.date === today ? text.published(time) : text.pending;
  $("overview").hidden = false;
  $("last-title").textContent = text.measuredTitle(label(last.date));
  $("last-value").textContent = percent(last.actual);
  $("last-forecast").textContent = last.forecast == null ? text.noForecast
    : text.compared(percent(last.forecast), number(difference(last)));
  $("next-title").textContent = text.expectedTitle(label(target));
  if (!expected) {
    $("next-value").textContent = "–";
    $("next-note").textContent = tooOld ? text.tooOld(delay) : text.noWeather;
    return;
  }
  const change = expected.forecast - last.actual;
  $("next-value").textContent = percent(expected.forecast);
  $("next-note").textContent = (Math.abs(change) < 0.005 ? text.noChange : text.change(number(Math.abs(change)), change < 0)) +
    " " + text.interval(percent(expected.low), percent(expected.high));
}

/* ---- the coming week ---- */
function renderWeek(week) {
  $("week-section").hidden = !week.length;
  $("week-note").textContent = text.weekNote(number(MODEL.tests.week[7].model, 1));
  $("week").replaceChildren();
  const weekday = new Intl.DateTimeFormat(settings.language, { weekday: "long", timeZone: "UTC" });
  for (const d of week) addRow($("week"), [text.weekday(dayMonth(d.date), weekday.format(new Date(d.date))), percent(d.forecast, 1),
    `${number(d.low, 1)} – ${number(d.high, 1)}`, d.rain == null ? "–" : `${number(d.rain, 0)} mm`]);
}

/* ---- forecasts recorded in advance ---- */
function renderRecord(days) {
  const recorded = days.map((d, i) => ({ ...d, previous: days[i - 1]?.actual })).filter(d => d.recordedAt);
  const measured = recorded.filter(d => d.actual != null && d.previous != null);
  $("record-section").hidden = !recorded.length;
  $("record").replaceChildren();
  if (!recorded.length) return;
  if (!measured.length) {
    $("record-note").textContent = text.recordEmpty(fullDate(recorded[0].date));
    return;
  }
  const mean = f => number(measured.reduce((sum, d) => sum + f(d), 0) / measured.length);
  const inside = measured.filter(d => d.actual >= d.low && d.actual <= d.high).length / measured.length * 100;
  $("record-note").textContent = text.recordNote(percent(inside, 0), percent(80, 0));
  for (const [name, value, unit] of [[text.recordDays, measured.length, text.recordSince(fullDate(measured[0].date))],
    [text.recordModel, mean(difference), text.points],
    [text.recordReference, mean(d => Math.abs(d.actual - d.previous)), text.pointsReference]]) {
    const cell = add($("record"), "div");
    add(cell, "div", name);
    add(cell, "b", value);
    add(cell, "span", unit, { class: "muted" });
  }
}

/* ---- reservoirs ---- */
function renderDams(dams) {
  if (!dams) { $("dams-note").textContent = text.damsOffline; return; }
  const NAMES = { omerli: "Ömerli", darlik: "Darlık", elmali: "Elmalı", terkos: "Terkos", alibey: "Alibey",
    buyukcekmece: "Büyükçekmece", sazlidere: "Sazlıdere", istrancalar: "Istrancalar", kazandere: "Kazandere", pabucdere: "Pabuçdere" };
  $("dams-note").textContent = text.damsNote(dayMonth(dams.date), dayMonth(dams.target));
  $("dams").replaceChildren();
  const cell = v => v == null ? "–" : number(v, 1);
  for (const d of [...dams.rows].sort((a, b) => b.capacity - a.capacity))
    addRow($("dams"), [NAMES[d.id], d.date === dams.date ? cell(d.actual) : "–", d.date === dams.date ? cell(d.forecast) : "–", cell(d.expected), number(d.mae)]);
  $("dams-box").hidden = false;
}

/* ---- tables ---- */
function renderTables({ days }) {
  const { chain, week, long_range: longRange, long_range_since_2026: longRange2026 } = MODEL.tests;
  const recent = days.map((d, i) => ({ ...d, previous: days[i - 1]?.actual }))
    .filter(d => d.actual != null && d.forecast != null && d.previous != null).slice(-30);
  const mean = f => recent.reduce((sum, d) => sum + f(d), 0) / recent.length;
  const addError = (name, model, unchanged, digits) => addRow($("errors"), [name, number(model, digits), number(unchanged, digits)]);
  $("errors").replaceChildren();
  if (recent.length) addError(text.lastMeasurements(recent.length), mean(difference), mean(d => Math.abs(d.actual - d.previous)), 2);
  addError(text.accuracy(1), chain[1].mae, chain[1].unchanged, 2);
  addError(text.accuracyLate, chain[3].mae, chain[3].unchanged, 2);
  addError(text.accuracy(7, true), week[7].model, week[7].unchanged, 1);
  for (const h of [30, 60, 90]) addError(text.accuracy(h), longRange[h].conditional, longRange[h].unchanged, 1);
  for (const h of [30, 60, 90]) addError(text.accuracy(h, true), longRange2026[h].forecast, longRange2026[h].unchanged, 1);
  $("long-range-note").textContent = text.accuracyNote(percent(longRange2026[90].coverage_pct, 0), percent(80, 0),
    [30, 60, 90].map(h => number(longRange[h].scenario_model, 0)));
  $("trained-until").textContent = text.trainedUntil(fullDate(MODEL.trained_until), fullDate(MODEL.long_range_trained_until));

  $("days").replaceChildren();
  for (const d of [...days].reverse()) addRow($("days"), [fullDate(d.date),
    d.forecast == null ? "–" : number(d.forecast),
    d.actual == null ? text.unpublished : number(d.actual),
    d.forecast == null || d.actual == null ? "–" : number(difference(d)),
    d.recordedAt ? `${dayMonth(d.recordedAt)} ${d.recordedAt.slice(11, 16)}` : "–"]);
}

/* ---- shared chart parts ---- */
function createSvg(box, height, label) {
  box.querySelector("svg")?.remove();
  const width = box.clientWidth;
  const svg = addSvg(null, "svg", { viewBox: `0 0 ${width} ${height}`, tabindex: 0, role: "img", "aria-label": label, style: `height:${height}px` });
  box.prepend(svg);
  return { svg, width };
}
/** Pointer, touch and arrow keys all select a point; `rows(i)` returns the tooltip lines. */
function addTooltip({ box, svg, width, top, bottom, count, xAt, rows }) {
  const tooltip = box.querySelector(".tooltip");
  const cursor = addSvg(svg, "path", { stroke: "var(--muted)", visibility: "hidden" });
  let selected = null;
  const show = i => {
    selected = i;
    cursor.setAttribute("d", `M${xAt(i)} ${top}V${bottom}`);
    cursor.setAttribute("visibility", "visible");
    tooltip.replaceChildren();
    const [title, ...lines] = rows(i);
    add(tooltip, "div", title);
    for (const [name, value] of lines) { const line = add(tooltip, "div"); add(line, "span", name); add(line, "b", value); }
    tooltip.hidden = false;
    const w = tooltip.offsetWidth, x = xAt(i);
    tooltip.style.left = Math.max(0, x + 14 + w > width ? x - w - 14 : x + 14) + "px";
  };
  const hide = () => { selected = null; tooltip.hidden = true; cursor.setAttribute("visibility", "hidden"); };
  const nearest = event => {
    const x = event.clientX - svg.getBoundingClientRect().left;
    let best = 0;
    for (let i = 1; i < count; i++) if (Math.abs(xAt(i) - x) < Math.abs(xAt(best) - x)) best = i;
    show(best);
  };
  hide();
  svg.addEventListener("pointermove", nearest);
  svg.addEventListener("pointerdown", nearest);
  svg.addEventListener("pointerleave", hide);
  svg.addEventListener("blur", hide);
  svg.addEventListener("focus", () => { if (selected == null) show(count - 1); });
  svg.addEventListener("keydown", event => {
    const step = { ArrowLeft: -1, ArrowRight: 1 }[event.key];
    if (!step) return;
    event.preventDefault();
    show(clamp((selected ?? count - 1) + step, count));
  });
}
const line = (svg, d, colour) => addSvg(svg, "path", { d, fill: "none", stroke: colour, "stroke-width": 2, "stroke-linejoin": "round", "stroke-linecap": "round" });
const dot = (svg, x, y, colour) => addSvg(svg, "circle", { cx: x, cy: y, r: 5, fill: colour, stroke: "var(--surface)", "stroke-width": 2 });

/* ---- forecast and actual ---- */
function createHistoryChart(days) {
  const box = $("chart"), buttons = document.querySelectorAll(".range button");
  let range = 30;

  function draw() {
    const height = 320, left = 38, right = 14, top = 14, bottom = height - 30;
    const { svg, width } = createSvg(box, height, text.historyChart);
    const lastIndex = dayIndex(days.at(-1).date);
    const shown = range ? days.filter(d => dayIndex(d.date) > lastIndex - range) : days;
    const firstIndex = dayIndex(shown[0].date);
    const values = shown.flatMap(d => [d.actual, d.forecast, d.low, d.high]).filter(v => v != null);
    let min = Math.min(...values), max = Math.max(...values);
    const step = [1, 2, 5, 10, 20].find(k => (max - min) / k <= 5) || 20;
    min = Math.floor(min / step) * step; max = Math.ceil(max / step) * step;
    const xOf = index => left + (index - firstIndex) / Math.max(1, lastIndex - firstIndex) * (width - left - right);
    const x = d => xOf(dayIndex(d.date));
    const y = v => bottom - (v - min) / (max - min || 1) * (bottom - top);
    const point = (d, v) => `${x(d).toFixed(1)} ${y(v).toFixed(1)}`;

    for (let v = min; v <= max; v += step) {
      addSvg(svg, "path", { d: `M${left} ${y(v)}H${width - right}`, stroke: "var(--line)" });
      addSvg(svg, "text", { x: left - 8, y: y(v) + 4, "text-anchor": "end" }, v);
    }
    const labels = Math.max(2, Math.floor((width - left) / 110));
    for (let i = 0; i < labels; i++) {
      const index = firstIndex + Math.round(i * (lastIndex - firstIndex) / (labels - 1));
      addSvg(svg, "text", { x: xOf(index), y: height - 8,
        "text-anchor": i === 0 ? "start" : i === labels - 1 ? "end" : "middle" }, dayMonth(dateAt(index)));
    }
    // Consecutive days are joined; the line breaks where days are missing.
    const runs = keep => shown.reduce((result, d) => {
      if (!keep(d)) return result;
      const run = result.at(-1);
      if (run && dayIndex(d.date) - dayIndex(run.at(-1).date) === 1) run.push(d); else result.push([d]);
      return result;
    }, []);
    for (const run of runs(d => d.forecast != null)) {
      if (run.length < 2) continue;
      addSvg(svg, "path", { fill: "var(--series)", "fill-opacity": .13,
        d: "M" + run.map(d => point(d, d.high)).join("L") + "L" + [...run].reverse().map(d => point(d, d.low)).join("L") + "Z" });
    }
    for (const run of runs(d => d.actual != null))
      line(svg, "M" + run.map(d => point(d, d.actual)).join("L") + (run.length === 1 ? "h.1" : ""), "var(--actual)");
    for (const d of shown) {
      if (d.forecast == null) continue;
      if (d.actual == null) {
        dot(svg, x(d), y(d.forecast), "var(--series)");
      } else {
        addSvg(svg, "circle", { cx: x(d), cy: y(d.forecast), r: shown.length > 100 ? 2 : 3, fill: "var(--surface)", stroke: "var(--series)", "stroke-width": 1.5 });
      }
    }
    addTooltip({ box, svg, width, top, bottom, count: shown.length, xAt: i => x(shown[i]), rows: i => {
      const d = shown[i], rows = [fullDate(d.date), [text.measured, d.actual == null ? text.unpublished : percent(d.actual)]];
      if (d.forecast != null) {
        rows.push([text.forecast, percent(d.forecast)], [text.range, `${number(d.low)} – ${number(d.high)}`]);
        if (d.actual != null) rows.push([text.deviation, text.withPoints(number(difference(d)))]);
      }
      return rows;
    } });
  }
  const mark = () => buttons.forEach(b => b.setAttribute("aria-pressed", +b.dataset.days === range));
  buttons.forEach(b => b.addEventListener("click", () => { range = +b.dataset.days; mark(); draw(); }));
  mark();
  return draw;
}

/* ---- 90 days and scenarios ---- */
function createLongRange({ base_date: baseDate, base_value: baseValue, path, scenarios }) {
  const yearSelect = $("scenario-year"), rainSlider = $("rain-factor"), box = $("long-range-chart");
  // A window that crosses New Year belongs to two years.
  const crossesYear = dayIndex(baseDate) + 90 >= Date.UTC(parts(baseDate)[0] + 1, 0, 1) / 864e5;
  const byRain = scenarios.years.map((y, i) => ({ ...y, i })).sort((a, b) => a.rain_mm - b.rain_mm);
  const options = byRain.map(y => add(yearSelect, "option", null, { value: y.i }));
  Object.assign(rainSlider, { min: 0, max: scenarios.factors.length - 1, step: 1 });
  rainSlider.value = scenarios.factors.indexOf(1);
  const selectedValues = () => scenarios.values[+yearSelect.value][+rainSlider.value];

  const offsets = [0, ...scenarios.steps];
  const dateAfter = n => dateAt(dayIndex(baseDate) + n);
  const lowest = Math.min(baseValue, ...path.map(p => p.low), ...scenarios.values.flat(2));
  const min = Math.max(0, Math.floor(lowest / 20) * 20), max = 100;

  function writeTexts() {
    $("horizons").replaceChildren();
    for (const p of path.filter(p => [30, 60, 90].includes(p.days))) {
      const cell = add($("horizons"), "div");
      add(cell, "div", text.daysLater(p.days));
      add(cell, "span", dayMonth(p.date), { class: "muted" });
      add(cell, "b", percent(p.forecast, 0));
      add(cell, "span", `${percent(p.low, 0)} – ${percent(p.high, 0)}`, { class: "muted" });
    }
    byRain.forEach((y, k) => {
      const note = k === 0 ? text.driest : k === byRain.length - 1 ? text.wettest : "";
      options[k].textContent = `${crossesYear ? `${y.year}-${y.year + 1}` : y.year} (${y.rain_mm} mm${note})`;
    });
    const factor = scenarios.factors[+rainSlider.value], label = text.rainChange(Math.round((factor - 1) * 100));
    $("rain-label").textContent = `${label} (${Math.round(scenarios.years[+yearSelect.value].rain_mm * factor)} mm)`;
    rainSlider.setAttribute("aria-valuetext", label);
    const v = selectedValues();
    $("scenario-result").textContent = text.scenarioResult(percent(v[2], 0), percent(v[5], 0), percent(v[8], 0));
  }
  function draw() {
    writeTexts();
    const height = 300, left = 38, right = 16, top = 14, bottom = height - 30;
    const { svg, width } = createSvg(box, height, text.longRangeChart);
    const x = n => left + n / 90 * (width - left - right);
    const y = v => bottom - (v - min) / (max - min) * (bottom - top);
    const point = (n, v) => `${x(n).toFixed(1)} ${y(v).toFixed(1)}`;
    for (let v = min; v <= max; v += max - min > 60 ? 20 : 10) {
      addSvg(svg, "path", { d: `M${left} ${y(v)}H${width - right}`, stroke: "var(--line)" });
      addSvg(svg, "text", { x: left - 8, y: y(v) + 4, "text-anchor": "end" }, v);
    }
    for (const n of [0, 30, 60, 90]) addSvg(svg, "text", { x: x(n), y: height - 8,
      "text-anchor": n === 0 ? "start" : n === 90 ? "end" : "middle" }, dayMonth(dateAfter(n)));
    const full = [{ days: 0, forecast: baseValue, low: baseValue, high: baseValue }, ...path];
    const scenario = [baseValue, ...selectedValues()];
    addSvg(svg, "path", { fill: "var(--series)", "fill-opacity": .13,
      d: "M" + full.map(p => point(p.days, p.high)).join("L") + "L" + [...full].reverse().map(p => point(p.days, p.low)).join("L") + "Z" });
    line(svg, "M" + full.map(p => point(p.days, p.forecast)).join("L"), "var(--series)");
    line(svg, "M" + scenario.map((v, i) => point(offsets[i], v)).join("L"), "var(--scenario)");
    dot(svg, x(90), y(full.at(-1).forecast), "var(--series)");
    dot(svg, x(90), y(scenario.at(-1)), "var(--scenario)");
    addTooltip({ box, svg, width, top, bottom, count: offsets.length, xAt: i => x(offsets[i]), rows: i => i === 0
      ? [text.lastMeasurementOn(fullDate(baseDate)), [text.measured, percent(baseValue)]]
      : [text.dayNumber(fullDate(dateAfter(offsets[i])), offsets[i]), [text.forecast, percent(full[i].forecast, 1)],
        [text.range, `${number(full[i].low, 1)} – ${number(full[i].high, 1)}`], [text.scenario, percent(scenario[i], 1)]] });
  }
  yearSelect.addEventListener("change", draw);
  rainSlider.addEventListener("input", draw);
  return draw;
}

/* ---- districts ---- */
function createDistricts(districts) {
  const signed = x => { const r = Math.round(x); return (r > 0 ? "+" : r < 0 ? "−" : "") + text.percent(Math.abs(r)); };
  const COLUMNS = [
    ["district", x => x[0].toLocaleUpperCase("tr") + x.slice(1).toLocaleLowerCase("tr")],
    ["litres_per_person_day", x => number(x, 0)],
    ["consumption_growth_pct", signed],
    ["population_growth_pct", signed],
    ["summer_winter_ratio", x => number(x)]];
  let sortBy = "litres_per_person_day", direction = -1;
  const filter = $("district-group");
  const options = ["", ...Object.keys(TEXTS.tr.groups)].map(id => add(filter, "option", null, { value: id }));

  const draw = () => {
    for (const option of options) option.textContent = option.value ? text.groups[option.value] : text.allGroups;
    $("district-header").replaceChildren(); $("districts").replaceChildren();
    COLUMNS.forEach(([key], i) => {
      const active = key === sortBy, header = add($("district-header"), "th", null, { scope: "col" });
      if (active) header.setAttribute("aria-sort", direction < 0 ? "descending" : "ascending");
      const button = add(header, "button", text.districtColumns[i] + (active ? (direction < 0 ? " ↓" : " ↑") : ""), { type: "button", class: "sort" });
      button.addEventListener("click", () => {
        direction = active ? -direction : key === "district" ? 1 : -1;
        sortBy = key;
        draw();
        document.querySelector("#district-header [aria-sort] button").focus();
      });
    });
    districts.filter(d => !filter.value || d.group === +filter.value)
      .sort((a, b) => direction * (sortBy === "district" ? a.district.localeCompare(b.district, "tr") : a[sortBy] - b[sortBy]))
      .forEach(d => addRow($("districts"), COLUMNS.map(([key, format]) => format(d[key]))));
  };
  filter.addEventListener("change", draw);
  return draw;
}
