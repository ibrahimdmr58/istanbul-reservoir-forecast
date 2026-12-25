// Run by test_page_texts.py. Prints the shape of the texts in both languages.
const fs = require("fs"), path = require("path");
const element = new Proxy(function () {}, { get: (_, key) => key === Symbol.toPrimitive ? () => "" : element, set: () => true, apply: () => element });
globalThis.document = { getElementById: () => element, querySelectorAll: () => [] };
globalThis.settings = { language: "tr", dark: false, onDeviceChange() {} };
(0, eval)(fs.readFileSync(path.join(__dirname, "..", "demo", "texts.js"), "utf8") + ";globalThis.TEXTS = TEXTS;");
const shape = value => typeof value === "function" ? `function(${value.length})`
  : Array.isArray(value) ? `list(${value.filter(Boolean).length})`
  : typeof value === "object" ? Object.fromEntries(Object.keys(value).sort().map(k => [k, shape(value[k])])) : typeof value;
console.log(JSON.stringify({ tr: shape(TEXTS.tr), en: shape(TEXTS.en) }));
