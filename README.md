# Seuchenampel für Home Assistant

Eine Dashboard-Karte, die zeigt, wie stark Corona, Grippe, Norovirus und RSV gerade an deinem
Ort und in Deutschland umgehen. Auswählbar sind alle Städte und Landkreise in Deutschland. Die Daten kommen vom Robert Koch-Institut
([SurvStat@RKI](https://survstat.rki.de/)), eine Anmeldung ist nicht nötig. Als Frühwarnung zeigt die
Karte zusätzlich, wie viel Corona, Grippe und RSV im Abwasser gemessen wird
([AMELAG](https://github.com/robert-koch-institut/Abwassersurveillance_AMELAG)).

![Karte in hellem und dunklem Design](docs/bilder/karte.png)

## Installation

**Über den Marketplace (ab Home Assistant 2026.11):** *Einstellungen › Marketplace › Über Link
hinzufügen*, dort `https://github.com/Allerweltstyp/hass-seuchenampel` eintragen, hinzufügen,
„Seuchenampel“ in der Liste öffnen, installieren und Home Assistant neu starten. Der
Marketplace verlangt dafür ein verbundenes GitHub-Konto. Unter *Apps* funktioniert die Adresse
nicht, denn die Seuchenampel ist eine Integration und keine App.

**Über HACS (bis Home Assistant 2026.10):** HACS › Menü oben rechts › *Benutzerdefinierte
Repositories*, dieselbe Adresse mit Typ *Integration* hinzufügen, herunterladen, neu starten.

**Von Hand:** Den Ordner `custom_components/seuchenampel` in den Ordner `custom_components`
neben deiner `configuration.yaml` kopieren und Home Assistant neu starten.

Danach:

1. *Einstellungen › Geräte & Dienste › Integration hinzufügen › Seuchenampel* und deine Stadt
   oder deinen Landkreis wählen.
2. Das Dashboard im Browser neu laden und über *Karte hinzufügen* die Karte „Seuchenampel“ wählen.

## Überschrift ausblenden oder ändern

Auf dem Dashboard die Karte bearbeiten und *Überschrift anzeigen* ausschalten oder eine eigene
Überschrift eintragen. In YAML: `show_title: false` oder `title: Meine Überschrift`.

Der Abwasser-Teil lässt sich mit *Abwasserwerte anzeigen* ausblenden (`show_wastewater: false`).

## Ort wechseln

*Einstellungen › Geräte & Dienste › Seuchenampel › Konfigurieren*. Kleinere Städte und Gemeinden
sind in ihrem Landkreis enthalten. Für Berlin gibt es die ganze Stadt und die einzelnen Bezirke.
Beim Wechsel entstehen neue Sensoren für den neuen Ort, die des alten Orts werden entfernt.

## Messstelle für das Abwasser

Gemessen wird an rund 75 Kläranlagen. Gibt es in deiner Stadt eine, wird sie automatisch genommen,
bei mehreren die mit den meisten angeschlossenen Einwohnern. In allen anderen Orten steht in der
Ortsspalte „keine Messstelle“. Unter *Konfigurieren › Abwasser* kannst du dann eine in der Nähe wählen.

## Werte erklärt

Das Info-Symbol unter jeder Tabelle klappt eine Erklärung auf, mit den Schwellen, die gerade
eingestellt sind.

## Farben ändern

Ebenfalls unter *Konfigurieren*. Voreingestellt sind
gemeldete Fälle je 100.000 Einwohner und Woche:

| Krankheit | Gelb ab | Rot ab |
| --- | --- | --- |
| Corona | 5 | 15 |
| Grippe | 5 | 15 |
| Norovirus | 3 | 6 |
| RSV | 1 | 4 |

Für das Abwasser gelten eigene Schwellen, in Tausend Genkopien je Liter. Norovirus misst das RKI
dort nicht.

| Krankheit | Gelb ab | Rot ab |
| --- | --- | --- |
| Corona | 100 | 250 |
| Grippe | 6 | 15 |
| RSV | 5 | 25 |

Die Werte sind an den Wintern 2023/24 bis 2025/26 ausgerichtet. Es sind **keine offiziellen
Warnstufen**. Grau bedeutet, dass die Daten veraltet sind.

## Nachricht aufs Handy

*Einstellungen › Automationen & Szenen › Blueprints › „Seuchenampel: Nachricht bei Gelb oder
Rot“ › Automatisierung erstellen*, Handy auswählen, speichern. Auf dem Handy muss die
Home-Assistant-App eingerichtet sein. Steigen mehrere Farben gleichzeitig, kommt eine
gemeinsame Nachricht.

Ohne diese Automatisierung kommen keine Nachrichten. Zum Abschalten die Automatisierung in der
Liste deaktivieren oder löschen.

Für eigene Automationen gibt es das Ereignis `seuchenampel_farbe_gestiegen` mit `text` und
`anstiege` sowie an jedem Sensor die Attribute `stufe` (`gruen`, `gelb`, `rot`, `grau`),
`trend`, `gelb_ab`, `rot_ab`, `fallzahl`, `woche`, `region` (`ort` oder `deutschland`) und `ort` (Name). Die
Abwassersensoren tragen das Attribut `quelle: abwasser` und statt der Woche `bis` (Datum).

## Wie die Zahlen zu lesen sind

- Angezeigt wird die letzte abgeschlossene Meldewoche. Eine neue Woche erscheint mittwochs,
  damit die meisten Nachmeldungen enthalten sind. Abgerufen wird zweimal täglich.
- Der Pfeil vergleicht mit der Vorwoche (ab 20 % Unterschied). Er fehlt bei weniger als zehn
  Fällen in beiden Wochen zusammen und rund um die Feiertage.
- Um Weihnachten und Neujahr wird weniger gemeldet. Die Karte weist darauf hin.
- Gezählt werden nur gemeldete Fälle, die tatsächlichen Zahlen liegen höher. In
  einzelnen Orten stehen oft nur wenige Fälle dahinter, die Werte können deshalb von Woche zu
  Woche stark springen.
- „Oldenburg“ ist die Stadt, „Landkreis Oldenburg“ der Landkreis. Das gilt für alle Orte mit
  gleichem Namen.
- Abwasserwerte hängen nicht davon ab, ob jemand zum Arzt geht oder getestet wird, und sind deshalb
  auch an Feiertagen aussagekräftig. Sie sagen aber nicht, wie viele Menschen krank sind, und
  schwanken an einzelnen Messstellen stark. Ein einzelner Ausschlag kann Zufall sein.
- Das RKI veröffentlicht Abwasserwerte wöchentlich, die Messwoche endet mittwochs. Der Pfeil
  erscheint nach oben oder unten ab Faktor 1,3 zur Vorwoche. Nach drei Wochen ohne neue Werte
  wird die Anzeige grau.
- Kläranlagen sind untereinander nur bedingt vergleichbar. Passe die Schwellen an, wenn die Farben
  an deinem Ort dauerhaft nicht passen.
- Antwortet das RKI nicht, bleiben die letzten Werte stehen.

## Entwicklung

```bash
python3.14 -m venv .venv && . .venv/bin/activate
pip install pytest-homeassistant-custom-component==0.13.375
pip install -c "$(python -c 'import homeassistant, pathlib; print(pathlib.Path(homeassistant.__file__).parent / "package_constraints.txt")')" -r tests/requirements.txt
pytest -c tests/pytest.ini tests
node --test tests/card.test.mjs
```

[Entwurf](docs/superpowers/specs/2026-12-23-seuchenampel-design.md) ·
[Umsetzungsplan](docs/superpowers/plans/2026-12-23-seuchenampel.md)

Daten: Robert Koch-Institut, SurvStat@RKI 2.0, https://survstat.rki.de\
Abwasser: Robert Koch-Institut, Abwassersurveillance AMELAG, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/deed.de), Wochenmittel und Farben eigene Berechnung
