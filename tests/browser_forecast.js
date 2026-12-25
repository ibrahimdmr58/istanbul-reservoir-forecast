// Run by test_browser_forecast.py: node browser_forecast.js input.json
const fs = require("fs"), path = require("path");
for (const file of ["model.js", "forecast.js"]) (0, eval)(fs.readFileSync(path.join(__dirname, "..", "demo", file), "utf8"));
const input = JSON.parse(fs.readFileSync(process.argv[2], "utf8"));
const forecaster = createForecaster(MODEL);
forecaster.addWeather(input.weather);
console.log(JSON.stringify({
  daily: input.daily.map(([base, target]) => forecaster.forecastDay(input.series, base, target)),
  weeks: input.weeks.map(base => forecaster.forecastWeek(input.series, base)),
  scales: input.ratios.map(ratios => forecaster.rollingScale(ratios)),
  dams: input.dams.map(([id, base, target]) =>
    forecaster.forecastDam(MODEL.dams.list.find(d => d.id === id), input.dam_series[id], base, target)),
  longRange: input.long_range.map(date => forecaster.forecastLongRange(input.series, date)),
}));
