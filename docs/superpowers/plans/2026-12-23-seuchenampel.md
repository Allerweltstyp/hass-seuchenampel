# Seuchenampel Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Eine Home-Assistant-Integration mit acht Sensoren und eigener Karte, die RKI-Wocheninzidenzen für Oldenburg und Deutschland als Ampel zeigt.

**Architecture:** `survstat.py` fragt ab und liest XML, `logic.py` rechnet ohne Home Assistant (Wochen, Farben, Trend), `coordinator.py` verbindet beides und speichert den letzten Stand. Sensoren tragen alle Angaben als Attribute; die Karte liest nur Sensoren.

**Tech Stack:** Python 3.14, Home Assistant, aiohttp, Vanilla-JS, pytest-homeassistant-custom-component.

**Spec:** docs/superpowers/specs/2026-12-23-seuchenampel-design.md

## Global Constraints
- Domain `seuchenampel`, Texte und Kommentare deutsch, keine zusätzlichen Python-Pakete, Mindestversion Home Assistant 2025.8.
- Schlüssel: Krankheiten `corona, grippe, norovirus, rsv`; Regionen `oldenburg, deutschland`; Stufen `gruen, gelb, rot, grau`; Trends `steigend, gleichbleibend, fallend` oder `None`.
- Schwellen: corona 5/15, grippe 5/15, norovirus 3/6, rsv 1/4. „Ab“ schließt den Wert ein.

## Review Focus
1. Rundung: 4,96 wird als 5,0 angezeigt und muss dann auch gelb sein (Task 1).
2. Jahreswechsel: Vorwoche von KW 1 liegt im Vorjahr, KW 53 gibt es nur manchmal (Tasks 1, 2).
3. RKI benennt eine Krankheit um: Fehler, nicht still „0 / grün“ (Task 2).
4. RKI antwortet mit HTTP 200, aber HTML oder SOAP-Fehler: letzte Werte bleiben (Tasks 2, 3).
5. Gelb-Schwelle ≥ Rot-Schwelle in den Einstellungen: verständliche Fehlermeldung (Task 4).

### Task 1: Farblogik

**Files:** Create `custom_components/seuchenampel/{__init__,const,logic}.py`, Test `tests/test_logic.py`

**Interfaces – Produces:**
- `Week = tuple[int, int]` (ISO-Jahr, Woche)
- `shown_week(today: date) -> Week`, `previous_week(week) -> Week`, `week_label(week) -> str`
- `is_holiday_week(week) -> bool`, `is_stale(week, today) -> bool`
- `level(value: float, yellow: float, red: float) -> str`
- `trend(week, value, before, cases, cases_before) -> str | None`
- `rises(old: Data | None, new: Data, thresholds, today) -> list[dict]` mit `Data = {"week": [j, w], "values": {region: {krankheit: {"inzidenz","fallzahl","inzidenz_vorwoche","fallzahl_vorwoche"}}}}`; Eintrag `{"region","krankheit","stufe","inzidenz"}`

- [ ] Tests: Di 22.12.2026 → KW 50, Mi 23.12. → KW 51; Mi 6.1.2027 → 2026-W53; Vorwoche von 2027-W1 ist 2026-W53, von 2026-W1 ist 2025-W52; Beschriftung `KW 51 · 14.–20.12.` und `KW 53 · 28.12.–3.1.`; Feiertag W52, W53/2026, W1/2026, nicht W51; veraltet ab 15 Tagen nach Wochenende, nicht bei 14; Farben an den Grenzen und bei 4,96; Trend bei ±20 %, zu wenig Fälle, Feiertags- und Folgewoche, Vorwoche 0; `rises` bei Anstieg, Absinken, fehlendem und veraltetem Altstand
- [ ] Tests schlagen fehl → implementieren → bestehen → Commit

### Task 2: RKI-Abfrage

**Files:** Create `custom_components/seuchenampel/survstat.py`, Test `tests/test_survstat.py`, `tests/fixtures/*.xml` (echte Antworten)

**Interfaces – Produces:** `class SurvStatError(Exception)`; `parse(xml: str) -> dict[Week, dict[str, float]]` (Schlüssel: RKI-Krankheitsname, leere Zelle fehlt); `async fetch(session, week) -> Data`

- [ ] Tests: echte Antwort für KW 51 ergibt Deutschland Grippe 15,12 und Oldenburg Corona 13,59 / 24 Fälle; RSV Oldenburg 0; `1.234,5` → 1234.5; HTML, SOAP-Fehler, HTTP 500 und Zeitüberschreitung → `SurvStatError`; fehlender Krankheitsname oder fehlende Woche für Deutschland → `SurvStatError`; KW 1 fragt zwei Jahre ab
- [ ] Rot → implementieren → grün → Commit

### Task 3: Koordinator und Sensoren

**Files:** Create `coordinator.py`, `sensor.py`, `manifest.json`; Modify `__init__.py`; Test `tests/test_integration.py`

**Interfaces:** Consumes Task 1 und 2. Produces acht Sensoren mit Attributen `region, krankheit, stufe, trend, fallzahl, woche, woche_text, feiertage, veraltet`; Ereignis `seuchenampel_farbe_gestiegen` mit `anstiege` (Liste) und `text` (fertiger Satz), eines je Abruf, beim Start erst nach vollständigem Hochfahren.

- [ ] Tests: acht Sensoren mit richtigen Werten; Ausfall behält Werte; Neustart ohne Netz lädt gespeicherte Werte; ohne gespeicherte Werte Einrichtung wird wiederholt; veraltet → grau; Anstieg feuert genau ein Ereignis, erster Abruf keines
- [ ] Rot → implementieren → grün → Commit

### Task 4: Einrichtung und Schwellen

**Files:** Create `config_flow.py`, `translations/{de,en}.json`; Test `tests/test_config_flow.py`

- [ ] Tests: Einrichtung ohne Eingaben, nur einmal möglich; geänderte Schwelle färbt Sensor um und feuert kein Ereignis; Gelb ≥ Rot → Fehler `gelb_ueber_rot`; de und en haben dieselben Schlüssel
- [ ] Rot → implementieren → grün → Commit

### Task 5: Karte

**Files:** Create `frontend/seuchenampel-card.js`; Modify `__init__.py`; Test `tests/card.test.mjs`, `tests/test_frontend.py`

**Interfaces:** Consumes die Sensorattribute, gefunden über `hass.entities[id].platform === "seuchenampel"` (umbenannte Sensoren funktionieren). Produces `custom:seuchenampel-card`, Option `title`.

- [ ] Tests: JS wird ausgeliefert und registriert; reine Funktion `buildRows(hass)` ordnet richtig, verträgt fehlende und nicht verfügbare Sensoren; Zahl mit Komma
- [ ] Rot → implementieren → grün; in Chrome hell, dunkel und schmal ansehen → Commit

### Task 6: Handy-Nachricht, Anleitung, CI

**Files:** Create `blueprints/automation/seuchenampel/farbe_gestiegen.yaml` (in der Integration), `README.md`, `hacs.json`, `.github/workflows/test.yml`; Modify `__init__.py`; Test `tests/test_blueprint.py`

- [ ] Tests: Vorlage wird nach `config/blueprints/automation/seuchenampel/` kopiert, vorhandene Datei bleibt unverändert; Automation aus der Vorlage schickt bei Ereignis genau eine Nachricht mit dem Text
- [ ] Rot → implementieren → grün → Commit
