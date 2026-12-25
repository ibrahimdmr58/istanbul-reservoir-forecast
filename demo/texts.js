/* The texts written by app.js in both languages, and the two buttons at the top.
   Fixed texts are in index.html: Turkish as content, English in data-en. */
"use strict";
const TEXTS = {
  tr: {
    title: "İstanbul Baraj Doluluk Tahmini",
    toDark: "Koyu temaya geç", toLight: "Açık temaya geç", otherLanguage: "Switch to English",
    months: ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık"],
    number: text => text.replace(".", ","),
    percent: value => `%${value}`,
    weekday: (day, weekday) => `${day} ${weekday}`,

    loadError: "Sayfa verileri yüklenemedi. Lütfen sayfayı yenileyin.",
    offline: date => `Güncel veriye ulaşılamıyor. ${date} tarihli son ölçüm gösteriliyor.`,
    published: time => `Bugünün verisi açıklandı${time ? ` (${time})` : ""}.`,
    pending: "Bugünün verisi henüz açıklanmadı. Açıklanana kadar beklenen değer gösteriliyor.",
    nearDays: { "-1": "Dün, ", 0: "Bugün, ", 1: "Yarın, " },
    measuredTitle: day => `${day}: ölçülen değer`,
    expectedTitle: day => `${day}: beklenen değer`,
    noForecast: "Bu gün için tahmin bulunmuyor.",
    compared: (forecast, deviation) => `Tahmin ${forecast}, sapma ${deviation} puan.`,
    tooOld: days => `Son ölçüm ${days} gün öncesine ait. Bu kadar eski veriyle tahmin üretilmiyor.`,
    noWeather: "Hava verilerine ulaşılamadığı için tahmin üretilemedi.",
    noChange: "Son ölçüme göre değişim beklenmiyor.",
    change: (points, falls) => `Son ölçüme göre ${points} puan ${falls ? "düşüş" : "artış"}.`,
    interval: (low, high) => `Tahmin aralığı ${low}\u00a0–\u00a0${high}.`,

    weekNote: deviation => `Hava tahminlerine dayanır. Nisan 2026'dan bu yana 7. gün tahminlerinin ortalama sapması ${deviation} puandır.`,

    recordEmpty: date => `Tahminler, ölçüm açıklanmadan önce kaydedilir. İlk kayıt ${date} tarihine aittir. Sonuçlar, ölçüm açıklandığında burada yer alacaktır.`,
    recordNote: (coverage, target) => `Ölçüm açıklanmadan önce kaydedilen tahminlerin sonuçları. Tahmin aralığının kapsama oranı ${coverage}, hedef ${target}.`,
    recordDays: "Değerlendirilen gün", recordSince: date => `${date} tarihinden itibaren`,
    recordModel: "Ortalama sapma", points: "puan",
    recordReference: "Referans sapma", pointsReference: "puan, doluluk değişmeseydi",

    damsOffline: "Baraj verilerine ulaşılamıyor.",
    damsNote: (measured, expected) => `Doluluk oranı, %. Ölçülen ve tahmin değerleri ${measured}, beklenen değerler ${expected} içindir.`,

    lastMeasurements: count => `Son ${count} ölçüm`,
    accuracy: (days, recent) => `${days} gün, ${recent ? "Nisan 2026 sonrası" : "2019-2024"}`,
    accuracyLate: "3 gün (geciken ölçüm), 2019-2024",
    accuracyNote: (coverage, target, [a, b, c]) => `2026 sonbaharı, 2000 yılından bu yana en yağışlı sonbahar olmuştur. 60 ve 90 günlük tahminler bu artışı öngörememiştir. 90 günlük tahmin aralığının Nisan 2026 sonrası kapsama oranı ${coverage}, hedef ${target}. Hava koşullarının bilindiği durumda senaryo modelinin 2019-2024 ortalama sapması 30, 60 ve 90 gün için sırasıyla ${a}, ${b} ve ${c} puandır.`,
    trainedUntil: (daily, longRange) => `Günlük tahmin ve baraj modelleri ${daily}, 90 günlük model ${longRange} tarihine kadarki ölçümlerle eğitilmiştir.`,
    unpublished: "açıklanmadı",

    measured: "Ölçülen", forecast: "Tahmin", range: "Aralık", deviation: "Sapma", scenario: "Senaryo",
    withPoints: value => `${value} puan`,
    historyChart: "Ölçülen doluluk ve tahminler. Günler arasında sol ve sağ ok tuşlarıyla geçilir. Değerler Günlük veriler tablosunda da yer alır.",
    longRangeChart: "90 günlük tahmin ve seçilen senaryo. Ok tuşlarıyla 10 günlük adımlarla ilerlenir.",
    lastMeasurementOn: date => `${date}, son ölçüm`,
    dayNumber: (date, day) => `${date} (${day}. gün)`,
    daysLater: days => `${days} gün sonra`,
    driest: ", en kurak", wettest: ", en yağışlı",
    rainChange: change => change ? `%${Math.abs(change)} ${change < 0 ? "az" : "fazla"}` : "değişiklik yok",
    scenarioResult: (a, b, c) => `Bu senaryoda hesaplanan doluluk: 30 gün sonra ${a}, 60 gün sonra ${b}, 90 gün sonra ${c}.`,

    allGroups: "Tümü",
    groups: { 1: "Düşük tüketim, durağan nüfus", 2: "Hızlı nüfus artışı", 3: "Yüksek tüketim, durağan nüfus", 4: "Yaz aylarında artan tüketim" },
    districtColumns: ["İlçe", "Kişi başı, litre/gün", "Tüketim artışı", "Nüfus artışı", "Yaz / kış oranı"],
  },
  en: {
    title: "Istanbul Reservoir Level Forecast",
    toDark: "Switch to the dark theme", toLight: "Switch to the light theme", otherLanguage: "Türkçeye geç",
    months: ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"],
    number: text => text,
    percent: value => `${value}%`,
    weekday: (day, weekday) => `${weekday}, ${day}`,

    loadError: "The page data could not be loaded. Please refresh the page.",
    offline: date => `Current data is unavailable. The last measurement, from ${date}, is shown.`,
    published: time => `Today's measurement has been published${time ? ` (${time} Istanbul time)` : ""}.`,
    pending: "Today's measurement has not been published yet. The expected value is shown until then.",
    nearDays: { "-1": "Yesterday, ", 0: "Today, ", 1: "Tomorrow, " },
    measuredTitle: day => `${day}: measured`,
    expectedTitle: day => `${day}: expected`,
    noForecast: "No forecast is available for this day.",
    compared: (forecast, deviation) => `Forecast ${forecast}, deviation ${deviation} points.`,
    tooOld: days => `The last measurement is ${days} days old. No forecast is made from data this old.`,
    noWeather: "No forecast could be made because the weather data is unavailable.",
    noChange: "No change is expected from the last measurement.",
    change: (points, falls) => `${points} points ${falls ? "below" : "above"} the last measurement.`,
    interval: (low, high) => `Forecast interval ${low}\u00a0–\u00a0${high}.`,

    weekNote: deviation => `Based on weather forecasts. Since April 2026, forecasts for the seventh day have deviated by ${deviation} points on average.`,

    recordEmpty: date => `Forecasts are recorded before the measurement is published. The first record is for ${date}. Results will appear here once the measurement is published.`,
    recordNote: (coverage, target) => `Results of the forecasts recorded before the measurement was published. The forecast interval covers ${coverage} of the measurements; the target is ${target}.`,
    recordDays: "Days evaluated", recordSince: date => `since ${date}`,
    recordModel: "Mean deviation", points: "points",
    recordReference: "Reference deviation", pointsReference: "points, assuming no change",

    damsOffline: "The reservoir data is unavailable.",
    damsNote: (measured, expected) => `Level, % of capacity. Measured and forecast values are for ${measured}, expected values for ${expected}.`,

    lastMeasurements: count => `Last ${count} measurements`,
    accuracy: (days, recent) => `${days} ${days === 1 ? "day" : "days"}, ${recent ? "since April 2026" : "2019-2024"}`,
    accuracyLate: "3 days (late measurement), 2019-2024",
    accuracyNote: (coverage, target, [a, b, c]) => `Autumn 2026 was the wettest since 2000, and the 60 and 90-day forecasts did not anticipate the rise. Since April 2026 the 90-day interval has covered ${coverage} of the measurements; the target is ${target}. With known weather, the scenario model deviated by ${a}, ${b} and ${c} points on average over 30, 60 and 90 days in 2019-2024.`,
    trainedUntil: (daily, longRange) => `The daily and reservoir models are trained on measurements up to ${daily}, the 90-day model on measurements up to ${longRange}.`,
    unpublished: "not published",

    measured: "Measured", forecast: "Forecast", range: "Interval", deviation: "Deviation", scenario: "Scenario",
    withPoints: value => `${value} points`,
    historyChart: "Measured levels and forecasts. Use the left and right arrow keys to move between days. The values are also in the Daily data table.",
    longRangeChart: "90-day forecast and the selected scenario. Use the arrow keys to move in steps of 10 days.",
    lastMeasurementOn: date => `${date}, last measurement`,
    dayNumber: (date, day) => `${date} (day ${day})`,
    daysLater: days => `In ${days} days`,
    driest: ", driest", wettest: ", wettest",
    rainChange: change => change ? `${Math.abs(change)}% ${change < 0 ? "less" : "more"}` : "unchanged",
    scenarioResult: (a, b, c) => `Calculated level in this scenario: ${a} in 30 days, ${b} in 60 days, ${c} in 90 days.`,

    allGroups: "All",
    groups: { 1: "Low use, stable population", 2: "Fast population growth", 3: "High use, stable population", 4: "Higher use in summer" },
    districtColumns: ["District", "Litres per person per day", "Growth in use", "Population growth", "Summer / winter ratio"],
  },
};
let text = TEXTS[settings.language];

(() => {
  const languageButton = document.getElementById("language"), themeButton = document.getElementById("theme");
  const label = (button, value) => { button.setAttribute("aria-label", value); button.title = value; };

  function showTheme() {
    label(themeButton, settings.dark ? text.toLight : text.toDark);
    document.getElementById("moon").toggleAttribute("hidden", settings.dark);
    document.getElementById("sun").toggleAttribute("hidden", !settings.dark);
  }
  function showLanguage() {
    const { language } = settings;
    text = TEXTS[language];
    document.title = text.title;
    for (const e of document.querySelectorAll("[data-en]")) {
      e.dataset.tr ??= e.textContent;
      e.textContent = e.dataset[language];
    }
    for (const e of document.querySelectorAll("[data-label-en]")) {
      e.dataset.labelTr ??= e.getAttribute("aria-label");
      e.setAttribute("aria-label", language === "en" ? e.dataset.labelEn : e.dataset.labelTr);
    }
    languageButton.textContent = language === "en" ? "TR" : "EN";
    languageButton.lang = language === "en" ? "tr" : "en";
    label(languageButton, text.otherLanguage);
    showTheme();
  }
  languageButton.addEventListener("click", () => {
    settings.switchLanguage();
    showLanguage();
    document.dispatchEvent(new Event("languageswitch")); // app.js writes its texts again
  });
  themeButton.addEventListener("click", () => { settings.switchTheme(); showTheme(); });
  settings.onDeviceChange(showTheme);
  showLanguage();
})();
