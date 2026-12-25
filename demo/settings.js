/* Theme and language. Loaded in <head>, so the page never flashes in the wrong theme. */
"use strict";
const settings = (() => {
  const KEY = "istanbul-reservoir-forecast-settings", root = document.documentElement;
  const system = matchMedia("(prefers-color-scheme: dark)");
  let saved = {};
  try { saved = JSON.parse(localStorage.getItem(KEY)) || {}; } catch { /* private window */ }
  const save = change => {
    Object.assign(saved, change);
    try { localStorage.setItem(KEY, JSON.stringify(saved)); } catch { /* the choice lasts until the page is closed */ }
  };
  const apply = () => {
    if (saved.theme) root.dataset.theme = saved.theme;
    root.lang = saved.language === "en" ? "en" : "tr";
  };
  apply();
  return {
    get language() { return root.lang; },
    /** The visitor's choice, or the setting of the device if there is none. */
    get dark() { return saved.theme ? saved.theme === "dark" : system.matches; },
    switchLanguage() { save({ language: root.lang === "en" ? "tr" : "en" }); apply(); },
    switchTheme() { save({ theme: this.dark ? "light" : "dark" }); apply(); },
    onDeviceChange: listener => system.addEventListener("change", listener),
  };
})();
