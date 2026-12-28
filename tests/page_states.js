// Run by test_page_states.py. Tries the page logic with a fake clock and fake sources.
const fs = require("fs"), path = require("path");
for (const file of ["data.js", "model.js", "forecast.js", "live.js"])
  (0, eval)(fs.readFileSync(path.join(__dirname, "..", "demo", file), "utf8"));
globalThis.document = { hidden: false, addEventListener() {} };
globalThis.setInterval = () => 0;
console.warn = () => {};
const toDate = n => new Date(n * 864e5).toISOString().slice(0, 10);
const toDay = date => Date.parse(date) / 864e5;
const stored = {};
globalThis.localStorage = { getItem: k => stored[k] ?? null, setItem: (k, v) => { stored[k] = v; } };

const site = { ...SITE_DATA, days: SITE_DATA.days.filter(d => d.date <= "2026-12-20").map(d => ({ ...d, forecast: null })) };
// A slow decline up to the last day; 1 mm of rain every day.
const history = last => {
  const rows = [], first = toDay("2026-10-01");
  for (let n = first; n <= toDay(last); n++) rows.push({ date: toDate(n), fill_rate: 80 - (n - first) * 0.1 });
  return rows;
};
async function attempt({ now, last, value = 71.5, offline, noWeather, damsOffline, keepStore, secondRain = 1, recorded = [] }) {
  let damRequests = 0;
  if (!keepStore) delete stored["istanbul-reservoir-forecast"];
  Date.now = () => Date.parse(now);
  globalThis.fetch = async url => {
    url = String(url);
    if (offline || (noWeather && url.includes("open-meteo"))) throw new Error("no network");
    let body;
    if (url.includes("/dams/")) { damRequests++; if (damsOffline) throw new Error("no network"); }
    if (url.includes("/history")) body = { data: history(last) };
    else if (url.includes("dolulukorani")) body = { fillRate: value, dams: [{ id: "omerli", fillRate: value }, { id: "papucdere", fillRate: 12.5 }], measuredAt: last + "T06:18:00.000Z" };
    else {
      const second = url.includes("models=ecmwf");
      if (second && secondRain == null) throw new Error("no network");
      const time = Array.from({ length: 100 }, (_, i) => toDate(toDay(now.slice(0, 10)) - 92 + i));
      const all = x => time.map(() => x);
      body = MODEL.weather_points.map(() => ({ daily: { time, precipitation_sum: all(second ? secondRain : 1), et0_fao_evapotranspiration: all(1), snowfall_sum: all(0), temperature_2m_mean: all(8) } }));
    }
    return { ok: true, json: async () => body };
  };
  const { today, last: lastDay, target, expected, live, delay, tooOld, longRange, dams, week, days } = await loadPageData({ ...site, days: [...site.days, ...recorded] }, MODEL);
  return { today, last: lastDay, target, expected, live, delay, tooOld, longRangeBase: longRange?.base_date ?? null, dams: await dams, week, days: days.slice(-2), damRequests };
}
(async () => {
  const r = {};
  r.published = await attempt({ now: "2027-01-05T09:00:00Z", last: "2027-01-05" });
  r.pending = await attempt({ now: "2027-01-06T04:00:00Z", last: "2027-01-05", keepStore: true });
  r.nextDay = await attempt({ now: "2027-01-06T09:00:00Z", last: "2027-01-06", value: 71.2, keepStore: true });
  const row = (date, actual) => ({ date, actual, forecast: 71, low: 70.9, high: 71.1, recorded: true, recorded_at: "2027-01-04T21:40:00+03:00" });
  r.recorded = await attempt({ now: "2027-01-05T09:00:00Z", last: "2027-01-05", recorded: [row("2027-01-05", null)] });
  r.recordedPending = await attempt({ now: "2027-01-05T04:00:00Z", last: "2027-01-04", recorded: [row("2027-01-05", null)] });
  r.night = await attempt({ now: "2027-01-05T21:30:00Z", last: "2027-01-05" });
  r.delayed = await attempt({ now: "2027-01-08T09:00:00Z", last: "2027-01-05" });
  r.tooOld = await attempt({ now: "2027-01-20T09:00:00Z", last: "2027-01-05" });
  r.noWeather = await attempt({ now: "2027-01-05T09:00:00Z", last: "2027-01-05", noWeather: true });
  r.twoModels = await attempt({ now: "2027-01-05T09:00:00Z", last: "2027-01-05", secondRain: 4 });
  r.negativeRain = await attempt({ now: "2027-01-05T09:00:00Z", last: "2027-01-05", secondRain: -0.2 });
  r.oneModel = await attempt({ now: "2027-01-05T09:00:00Z", last: "2027-01-05", secondRain: null });
  r.damsOffline = await attempt({ now: "2027-01-05T09:00:00Z", last: "2027-01-05", damsOffline: true });
  r.offline = await attempt({ now: "2027-01-05T09:00:00Z", offline: true });
  console.log(JSON.stringify(r));
})();
