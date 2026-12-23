// Karte: Zuordnung der Sensoren zu Zeilen. Start: node --test tests/card.test.mjs
import assert from "node:assert/strict";
import { test } from "node:test";
import { buildHeadline, buildView } from "../custom_components/seuchenampel/frontend/seuchenampel-card.js";

const names = ["corona", "grippe", "norovirus", "rsv"];

function hass(change = {}) {
  const entities = { "sensor.fremd": { platform: "anderes" } };
  const states = { "sensor.fremd": { state: "99", attributes: { region: "ort", krankheit: "corona" } } };
  for (const region of ["deutschland", "ort"]) {
    for (const krankheit of names) {
      const id = `sensor.umbenannt_${region}_${krankheit}`;
      entities[id] = { platform: "seuchenampel" };
      states[id] = {
        state: "6.2",
        attributes: {
          region, ort: region === "ort" ? "Landkreis Ammerland" : "Deutschland", krankheit, stufe: "gelb", trend: "steigend", fallzahl: 1234,
          woche_text: "KW 51 · 14.–20.12.", feiertage: false, veraltet: false, ...change,
        },
      };
    }
  }
  return { entities, states };
}

test("vier Zeilen, Ort vor Deutschland, auch bei umbenannten Sensoren", () => {
  const view = buildView(hass());
  assert.deepEqual(view.rows.map((r) => r.name), ["Corona", "Grippe", "Norovirus", "RSV"]);
  assert.deepEqual(view.rows[1].cells.map((c) => c.entityId), [
    "sensor.umbenannt_ort_grippe", "sensor.umbenannt_deutschland_grippe",
  ]);
  assert.deepEqual(view.regions, ["Landkreis Ammerland", "Deutschland"]);
  assert.equal(view.week, "KW 51 · 14.–20.12.");
  assert.equal(view.notice, "");
});

test("Zahl mit Komma, Farbe und Trend auch als Text", () => {
  const cell = buildView(hass()).rows[1].cells[0];
  assert.equal(cell.text, "6,2");
  assert.equal(cell.level, "gelb");
  assert.equal(cell.trend, "steigend");
  assert.equal(cell.label, "Grippe, Landkreis Ammerland: 6,2 je 100.000, gelb, steigend, 1.234 Fälle");
});

test("Hinweise für Feiertage und veraltete Daten", () => {
  assert.equal(buildView(hass({ feiertage: true })).notice, "Feiertage, Werte vermutlich zu niedrig");
  assert.equal(buildView(hass({ feiertage: true, veraltet: true })).notice, "Daten veraltet");
});

test("nicht verfügbare und fehlende Sensoren", () => {
  const h = hass();
  h.states["sensor.umbenannt_ort_corona"] = { state: "unavailable", attributes: {} };
  h.entities["sensor.umbenannt_ort_corona"] = { platform: "seuchenampel" };
  delete h.states["sensor.umbenannt_deutschland_rsv"];
  const view = buildView(h);
  assert.equal(view.rows[0].cells[0].text, "–");
  assert.equal(view.rows[0].cells[0].level, "grau");
  assert.equal(view.rows[3].cells[1].entityId, undefined);
  assert.equal(view.week, "KW 51 · 14.–20.12.");
});

test("ganz ohne Sensoren", () => {
  const view = buildView({ entities: {}, states: {} });
  assert.equal(view.notice, "Keine Daten");
  assert.equal(view.week, "");
});

test("keine einzige Meldung wird als 0 gezeigt, gerundete 0,0 bleibt", () => {
  const h = hass({ fallzahl: 0 });
  for (const s of Object.values(h.states)) s.state = "0";
  assert.equal(buildView(h).rows[0].cells[0].text, "0");
  const few = hass({ fallzahl: 26 });
  for (const s of Object.values(few.states)) s.state = "0.0";
  assert.equal(buildView(few).rows[0].cells[0].text, "0,0");
});

test("trägt sich erst ein, wenn Home Assistant geladen ist, und dann in dessen Registrierung", async () => {
  const registry = (name) => ({
    name, defined: [], get: () => undefined, define(tag) { this.defined.push(tag); },
  });
  let ready;
  const early = { ...registry("Browser"), whenDefined: () => new Promise((resolve) => { ready = resolve; }) };
  const late = registry("Home Assistant");
  globalThis.window = globalThis;
  globalThis.customElements = early;
  await import("../custom_components/seuchenampel/frontend/seuchenampel-card.js?erneut");
  assert.deepEqual(early.defined, []);
  globalThis.customElements = late;
  ready();
  await new Promise(setImmediate);
  assert.deepEqual(early.defined, []);
  assert.deepEqual(late.defined, ["seuchenampel-card"]);
  delete globalThis.customElements;
});

test("Überschrift: voreingestellt, eigene oder ausgeblendet", () => {
  assert.equal(buildHeadline({}), "Seuchenampel");
  assert.equal(buildHeadline({ title: "Viren" }), "Viren");
  assert.equal(buildHeadline({ title: "Viren", show_title: true }), "Viren");
  assert.equal(buildHeadline({ title: "Viren", show_title: false }), "");
});
