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
  assert.equal(buildView(hass({ feiertage: true })).notice, "Feiertage, Meldezahlen vermutlich zu niedrig");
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

function withWastewater(site) {
  const h = hass();
  for (const [region, ort] of [["ort", site], ["deutschland", "Deutschland"]]) {
    if (!ort) continue;
    for (const krankheit of ["corona", "grippe", "rsv"]) {
      const id = `sensor.w_${region}_${krankheit}`;
      h.entities[id] = { platform: "seuchenampel" };
      h.states[id] = {
        state: "13.4",
        attributes: {
          quelle: "abwasser", region, ort, krankheit, stufe: "rot", trend: "fallend", bis: "2026-12-16",
          woche_text: "Woche bis 16.12.", unter_bestimmungsgrenze: false, veraltet: false,
        },
      };
    }
  }
  return h;
}

test("Abwasser: eigener Teil ohne Norovirus, Meldezahlen bleiben unberührt", () => {
  const view = buildView(withWastewater("Oldenburg"));
  assert.equal(view.rows[1].cells[0].text, "6,2");
  assert.equal(view.week, "KW 51 · 14.–20.12.");
  assert.equal(view.regions[0], "Landkreis Ammerland");
  assert.deepEqual(view.wastewater.rows.map((r) => r.name), ["Corona", "Grippe", "RSV"]);
  assert.equal(view.wastewater.site, "Oldenburg");
  assert.equal(view.wastewater.week, "Woche bis 16.12.");
  assert.equal(
    view.wastewater.rows[1].cells[0].label,
    "Grippe im Abwasser, Oldenburg: 13,4 Tausend Genkopien je Liter, rot, fallend, Woche bis 16.12.",
  );
});

test("Abwasser: Messstelle nur nennen, wenn sie anders heißt als der Ort", () => {
  assert.equal(buildView(withWastewater("Landkreis Ammerland")).wastewater.site, "");
  const none = buildView(withWastewater(null)).wastewater;
  assert.equal(none.site, "keine Messstelle");
  assert.equal(none.rows[0].cells[0].text, "–");
  assert.equal(buildView(hass()).wastewater, null);
});

test("Erklärung nennt die eingestellten Schwellen", () => {
  const limits = { gelb_ab: 5, rot_ab: 12.5 };
  const h = withWastewater("Oldenburg");
  for (const state of Object.values(h.states)) Object.assign(state.attributes, limits);
  const view = buildView(h);
  assert.deepEqual(view.limits[0], { name: "Corona", yellow: "5", red: "12,5" });
  assert.equal(view.limits.length, 4);
  assert.deepEqual(view.wastewater.limits.map((l) => l.name), ["Corona", "Grippe", "RSV"]);
  assert.deepEqual(buildView({ entities: {}, states: {} }).limits, []);
});
