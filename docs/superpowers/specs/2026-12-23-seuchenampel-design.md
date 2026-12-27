# Seuchenampel für Home Assistant: Entwurf

Freigegeben am 23.12.2026.

**Zweck:** Eine Dashboard-Karte zeigt, wie stark Corona, Grippe, Norovirus und RSV gerade in Oldenburg und in Deutschland umgehen, damit man rechtzeitig vorsorgt (Maske, Hygiene, weniger Menschenmengen).

## Karte
- Tabelle: vier Krankheiten (Corona, Grippe, Norovirus, RSV) × zwei Spalten (Oldenburg, Deutschland), je Wert ein Farbpunkt, die Inzidenz mit einer Nachkommastelle und ein Trendpfeil. Keine Gesamtfarbe.
- Kopf: „Seuchenampel“ und „KW 51 · 14.–20.12.“. Fuß: „Gemeldete Fälle je 100.000 · Quelle: RKI“.
- Tipp auf einen Wert öffnet den Verlauf. Folgt hellem/dunklem Design, passt auf Handy und Tablet, ist über „Karte hinzufügen“ wählbar.

## Farben
Schwellen je Krankheit, für beide Regionen gleich, in den Einstellungen änderbar (Fälle je 100.000 und Woche):
Corona 5/15, Grippe 5/15, Norovirus 3/6, RSV 1/4 (gelb ab / rot ab). Grau = keine aktuellen Daten.
Eigene Festlegung anhand der Winter 2023/24 bis 2025/26, keine offiziellen Warnstufen.

## Trend und Feiertage
- Steigend/fallend ab 20 % Unterschied zur Vorwoche, sonst gleichbleibend. Kein Pfeil, wenn beide Wochen zusammen weniger als zehn Fälle haben.
- Wochen mit 25.12. oder 1.1.: Hinweis „Feiertage, Werte vermutlich zu niedrig“. In diesen Wochen und in der Woche danach kein Pfeil.

## Nachricht
Mitgelieferte Automationsvorlage: Nachricht, wenn eine Farbe auf Gelb oder Rot steigt; auszuwählen ist nur das Handy. Keine Nachricht beim Absinken, nach Neustart oder nach einem Datenausfall.

## Daten
- SurvStat (RKI), ohne Anmeldung, zweimal täglich. Stadt Oldenburg (03403), nicht Landkreis.
- Immer die letzte abgeschlossene Meldewoche (ISO); auf eine neue Woche springt die Anzeige mittwochs.
- Keine Meldung in Oldenburg = 0, aber nur bei erfolgreichem Abruf.
- Ausfall: letzte Werte bleiben (auch nach Neustart). Endet ihre Woche vor mehr als 14 Tagen: grau und „Daten veraltet“.

## Technik
- Acht Sensoren (Krankheit × Region) mit Inzidenz, Fallzahl, Woche, Farbe, Trend. Karte in der Integration enthalten und automatisch geladen. Einrichtung nur über die Oberfläche.
- Abfrage, Farblogik und Karte sind getrennte Teile.

## Geprüfte Bauweisen
1. Integration mit eigener Karte (gewählt): fertige Karte, mehr Pflege.
2. Integration mit Standardkarte: weniger Pflege, schlichter.
3. Nur YAML: keine Installation, aber umständliche Abfrage.

## Nicht enthalten
Andere Orte, weitere Krankheiten, Prognosen, medizinische Empfehlungen. Abwasserdaten aus Oldenburg sind eine spätere Ergänzung.

## Ergänzung 1.1: Ort auswählbar
- Ein Ort je Installation, wählbar bei der Einrichtung und später in den Einstellungen: alle 411 Städte und Landkreise aus SurvStat, dazu Berlin gesamt. Die Spalte trägt den Namen des Orts.
- Ortswechsel: neue Sensoren, die alten werden entfernt, keine Nachricht durch den Wechsel.
- Fehlt für einen kleinen Ort eine Woche ganz, gab es keine Meldung (0). Hat er gar keine Zeile, ist das ein Fehler.
- Bestehende Einrichtungen aus 1.0 bleiben bei Oldenburg, mit Sensoren, Schwellen und Verlauf.

## Ergänzung 1.2: Abwasser

Von Marcel gewünscht am 2026-12-27: Abwasserwerte ergänzen, mit eigenen Schwellen, ohne Norovirus.

- Quelle ist der AMELAG-Datensatz des RKI auf GitHub. Die kleine Deutschland-Datei wird zweimal täglich
  geprüft, die große Datei mit allen Messstellen nur geladen, wenn dort neue Werte stehen.
- Eigener Abruf und eigener Speicher: Fällt das Abwasser aus, bleiben die Meldezahlen unberührt.
- Voreingestellte Schwellen (Tausend Genkopien je Liter): Corona 100/250, Grippe 6/15, RSV 5/25. Bei
  diesen Werten lag die bundesweite Inzidenz in den vergangenen Wintern etwa bei ihren eigenen Schwellen.
- Rückblick Oldenburg: Die Grippe wurde im Abwasser 0 bis 4 Wochen früher gelb als bei den Meldezahlen,
  RSV in zwei Wintern 6 Wochen früher. Für Corona zeigt sich kein klarer Vorsprung.
