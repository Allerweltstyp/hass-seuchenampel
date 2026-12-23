// Karte: Zuordnung der Sensoren zu Zeilen. Start: node --test tests/card.test.mjs
import assert from "node:assert/strict";
import { test } from "node:test";
import { buildView } from "../custom_components/seuchenampel/frontend/seuchenampel-card.js";

const names = ["corona", "grippe", "norovirus", "rsv"];

function hass(change = {}) {
  const entities = { "sensor.fremd": { platform: "anderes" } };
  const states = { "sensor.fremd": { state: "99", attributes: { region: "oldenburg", krankheit: "corona" } } };
  for (const region of ["deutschland", "oldenburg"]) {
    for (const krankheit of names) {
      const id = `sensor.umbenannt_${region}_${krankheit}`;
      entities[id] = { platform: "seuchenampel" };
      states[id] = {
        state: "6.2",
        attributes: {
          region, krankheit, stufe: "gelb", trend: "steigend", fallzahl: 1234,
          woche_text: "KW 51 · 14.–20.12.", feiertage: false, veraltet: false, ...change,
        },
      };
    }
  }
  return { entities, states };
}

test("vier Zeilen, Oldenburg vor Deutschland, auch bei umbenannten Sensoren", () => {
  const view = buildView(hass());
  assert.deepEqual(view.rows.map((r) => r.name), ["Corona", "Grippe", "Norovirus", "RSV"]);
  assert.deepEqual(view.rows[1].cells.map((c) => c.entityId), [
    "sensor.umbenannt_oldenburg_grippe", "sensor.umbenannt_deutschland_grippe",
  ]);
  assert.equal(view.week, "KW 51 · 14.–20.12.");
  assert.equal(view.notice, "");
});

test("Zahl mit Komma, Farbe und Trend auch als Text", () => {
  const cell = buildView(hass()).rows[1].cells[0];
  assert.equal(cell.text, "6,2");
  assert.equal(cell.level, "gelb");
  assert.equal(cell.trend, "steigend");
  assert.equal(cell.label, "Grippe in Oldenburg: 6,2 je 100.000, gelb, steigend, 1.234 Fälle");
});

test("Hinweise für Feiertage und veraltete Daten", () => {
  assert.equal(buildView(hass({ feiertage: true })).notice, "Feiertage, Werte vermutlich zu niedrig");
  assert.equal(buildView(hass({ feiertage: true, veraltet: true })).notice, "Daten veraltet");
});

test("nicht verfügbare und fehlende Sensoren", () => {
  const h = hass();
  h.states["sensor.umbenannt_oldenburg_corona"] = { state: "unavailable", attributes: {} };
  h.entities["sensor.umbenannt_oldenburg_corona"] = { platform: "seuchenampel" };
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
