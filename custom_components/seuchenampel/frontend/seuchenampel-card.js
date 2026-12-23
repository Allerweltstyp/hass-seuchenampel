// Dashboard-Karte der Seuchenampel. Liest nur die Sensoren der Integration.

const REGIONS = ["ort", "deutschland"];
const DISEASES = { corona: "Corona", grippe: "Grippe", norovirus: "Norovirus", rsv: "RSV" };
const LEVEL_TEXT = { gruen: "grün", gelb: "gelb", rot: "rot", grau: "keine aktuellen Daten" };
const TREND_ICON = {
  steigend: "mdi:arrow-top-right",
  gleichbleibend: "mdi:arrow-right",
  fallend: "mdi:arrow-bottom-right",
};

const oneDecimal = new Intl.NumberFormat("de-DE", { minimumFractionDigits: 1, maximumFractionDigits: 1 });
const whole = new Intl.NumberFormat("de-DE", { useGrouping: "always" });

function buildCell(krankheit, regionName, entityId, state) {
  const place = `${DISEASES[krankheit]}, ${regionName}`;
  const value = Number.parseFloat(state?.state);
  if (Number.isNaN(value)) {
    return { entityId, text: "–", level: "grau", trend: null, label: `${place}: keine Daten` };
  }
  const { stufe, trend, fallzahl } = state.attributes;
  const text = fallzahl === 0 ? "0" : oneDecimal.format(value);
  const label = [
    `${place}: ${text} je 100.000`,
    LEVEL_TEXT[stufe],
    trend,
    `${whole.format(fallzahl)} ${fallzahl === 1 ? "Fall" : "Fälle"}`,
  ];
  return { entityId, text, level: stufe, trend: trend ?? null, label: label.filter(Boolean).join(", ") };
}

/** Alles, was die Karte zeigt, als einfache Daten. */
export function buildView(hass) {
  const found = {};
  const names = { ort: "Ort", deutschland: "Deutschland" };
  let sample = null;
  for (const [entityId, entry] of Object.entries(hass.entities)) {
    if (entry.platform !== "seuchenampel") continue;
    const state = hass.states[entityId];
    const { region, krankheit, woche_text: week } = state?.attributes ?? {};
    if (!region || !krankheit) continue;
    found[`${region}.${krankheit}`] = [entityId, state];
    names[region] = state.attributes.ort ?? names[region];
    if (week) sample = state.attributes;
  }
  const rows = Object.keys(DISEASES).map((krankheit) => ({
    name: DISEASES[krankheit],
    cells: REGIONS.map((region) =>
      buildCell(krankheit, names[region], ...(found[`${region}.${krankheit}`] ?? [])),
    ),
  }));
  let notice = "";
  if (!sample) notice = "Keine Daten";
  else if (sample.veraltet) notice = "Daten veraltet";
  else if (sample.feiertage) notice = "Feiertage, Werte vermutlich zu niedrig";
  return { week: sample?.woche_text ?? "", notice, regions: REGIONS.map((region) => names[region]), rows };
}

/** Text der Überschrift, leer wenn sie ausgeblendet ist. */
export function buildHeadline(config) {
  return config.show_title === false ? "" : config.title || "Seuchenampel";
}

const STYLE = `
  ha-card { padding: 16px; container-type: inline-size; }
  header { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: baseline; gap: 0 12px; }
  h2 { margin: 0; font-size: var(--ha-font-size-l, 18px); font-weight: 500; }
  .week, .source, th { color: var(--secondary-text-color); font-size: var(--ha-font-size-s, 12px); }
  .week span { display: inline-block; white-space: pre; }
  .notice { display: flex; align-items: center; gap: 6px; margin-top: 8px; font-size: var(--ha-font-size-s, 12px); }
  .notice ha-icon { --mdc-icon-size: 16px; color: var(--warning-color, #ffa600); }
  table { width: 100%; border-collapse: collapse; margin: 12px 0 8px; table-layout: fixed; }
  th { text-align: left; font-weight: 400; padding: 4px 0; overflow-wrap: break-word; hyphens: auto; }
  thead :is(th, td) { vertical-align: bottom; padding-bottom: 4px; }
  ha-card > table:first-child { margin-top: 0; }
  ha-card > .notice:first-child { margin-top: 0; }
  thead th:not(:first-child) { padding-left: 8px; }
  tbody th { color: var(--primary-text-color); font-size: var(--ha-font-size-m, 14px); }
  td { padding: 0; }
  tbody tr { border-top: 1px solid var(--divider-color); }
  button {
    display: flex; align-items: center; gap: 8px; width: 100%; min-height: 44px; padding: 0 8px;
    border: 0; border-radius: 8px; background: none; color: var(--primary-text-color);
    font: inherit; font-size: var(--ha-font-size-l, 16px); font-variant-numeric: tabular-nums; cursor: pointer;
  }
  button:hover { background: rgba(127, 127, 127, 0.12); }
  button:focus-visible { outline: 2px solid var(--primary-color); outline-offset: -2px; }
  button:disabled { cursor: default; background: none; }
  .dot { flex: none; width: 14px; height: 14px; border-radius: 50%; background: var(--disabled-color, #9e9e9e); }
  .gruen .dot { background: var(--green-color, #43a047); }
  .gelb .dot { background: var(--amber-color, #ffb300); }
  .rot .dot { background: var(--red-color, #e53935); }
  .number { min-width: 2.6em; text-align: right; }
  button ha-icon { --mdc-icon-size: 18px; color: var(--secondary-text-color); }
  @container (max-width: 300px) { button { gap: 4px; padding: 0 2px; } }
`;

function element(tag, props = {}, ...children) {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...children);
  return node;
}

function icon(name) {
  const node = document.createElement("ha-icon");
  node.setAttribute("icon", name);
  return node;
}

// In Node (Tests) gibt es kein HTMLElement
class SeuchenampelCard extends (globalThis.HTMLElement ?? class {}) {
  static getStubConfig() {
    return { show_title: true };
  }

  static getConfigForm() {
    const labels = { show_title: "Überschrift anzeigen", title: "Eigene Überschrift" };
    return {
      schema: [
        { name: "show_title", default: true, selector: { boolean: {} } },
        { name: "title", selector: { text: {} } },
      ],
      computeLabel: (field) => labels[field.name],
    };
  }

  setConfig(config) {
    this._config = config;
    this._shown = undefined;
    if (this._hass) this.hass = this._hass;
  }

  set hass(hass) {
    this._hass = hass;
    if (!this._config) return;
    const view = buildView(hass);
    const key = JSON.stringify(view);
    if (key === this._shown) return;
    this._shown = key;
    this._render(view);
  }

  getCardSize() {
    return 5;
  }

  getGridOptions() {
    return { columns: 12, min_columns: 6, rows: "auto" };
  }

  _render(view) {
    const root = this.shadowRoot ?? this.attachShadow({ mode: "open" });
    const headline = buildHeadline(this._config);
    // Schmal nur zwischen Woche und Datum umbrechen, nicht im Datum
    const week = element("span", { className: "week" }, ...view.week.split(/(?<=· )/).map((part) => element("span", { textContent: part })));
    // Ohne Überschrift rückt die Woche in die sonst leere Ecke der Tabelle
    const corner = headline ? element("th", { scope: "col", ariaLabel: "Krankheit" }) : element("td", {}, week);
    const head = element("tr", {}, corner);
    head.append(...view.regions.map((name) => element("th", { scope: "col", textContent: name })));
    const body = view.rows.map((row) =>
      element(
        "tr", {},
        element("th", { scope: "row", textContent: row.name }),
        ...row.cells.map((cell) => element("td", {}, this._button(cell))),
      ),
    );
    const parts = headline ? [element("header", {}, element("h2", { textContent: headline }), week)] : [];
    if (view.notice) {
      parts.push(element("div", { className: "notice" }, icon("mdi:alert-circle-outline"), view.notice));
    }
    parts.push(
      element("table", {}, element("thead", {}, head), element("tbody", {}, ...body)),
      element("div", { className: "source", textContent: "Gemeldete Fälle je 100.000 · Quelle: RKI" }),
    );
    root.replaceChildren(element("style", { textContent: STYLE }), element("ha-card", {}, ...parts));
  }

  _button(cell) {
    const button = element(
      "button",
      { type: "button", className: cell.level, title: cell.label, ariaLabel: cell.label, disabled: !cell.entityId },
      element("span", { className: "dot" }),
      element("span", { className: "number", textContent: cell.text }),
    );
    if (cell.trend) button.append(icon(TREND_ICON[cell.trend]));
    button.addEventListener("click", () => {
      this.dispatchEvent(
        new CustomEvent("hass-more-info", { bubbles: true, composed: true, detail: { entityId: cell.entityId } }),
      );
    });
    return button;
  }
}

async function register() {
  // Home Assistant ersetzt beim Laden die Registrierung für eigene Elemente. Wer sich
  // vorher einträgt, wird danach nicht mehr gefunden, deshalb auf die Oberfläche warten.
  await customElements.whenDefined("home-assistant");
  if (customElements.get("seuchenampel-card")) return;
  customElements.define("seuchenampel-card", SeuchenampelCard);
}

if (globalThis.customElements) {
  register();
  window.customCards = window.customCards ?? [];
  window.customCards.push({
    type: "seuchenampel-card",
    name: "Seuchenampel",
    description: "Corona, Grippe, Norovirus und RSV an deinem Ort und in Deutschland",
    preview: true,
  });
}
