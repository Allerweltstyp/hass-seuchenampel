"""Farblogik: Wochen, Farben, Trend, Anstiege."""
from datetime import date

import pytest

from custom_components.seuchenampel import logic

THRESHOLDS = {"corona": (5, 15), "grippe": (5, 15), "norovirus": (3, 6), "rsv": (1, 4)}


def data(week, grippe=0.0):
    def cell(value):
        return {"inzidenz": value, "fallzahl": 20, "inzidenz_vorwoche": value, "fallzahl_vorwoche": 20}

    return {
        "week": list(week),
        "values": {
            region: {k: cell(grippe if k == "grippe" and region == "oldenburg" else 0.0) for k in THRESHOLDS}
            for region in ("oldenburg", "deutschland")
        },
    }


@pytest.mark.parametrize(("today", "week"), [
    (date(2026, 12, 21), (2026, 50)),  # Montag
    (date(2026, 12, 22), (2026, 50)),  # Dienstag
    (date(2026, 12, 23), (2026, 51)),  # Mittwoch
    (date(2026, 12, 27), (2026, 51)),  # Sonntag
    (date(2027, 1, 6), (2026, 53)),
    (date(2027, 1, 13), (2027, 1)),
])
def test_neue_woche_erscheint_mittwochs(today, week):
    assert logic.shown_week(today) == week


@pytest.mark.parametrize(("week", "before"), [
    ((2026, 51), (2026, 50)), ((2027, 1), (2026, 53)), ((2026, 1), (2025, 52)),
])
def test_vorwoche_ueber_den_jahreswechsel(week, before):
    assert logic.previous_week(week) == before


@pytest.mark.parametrize(("week", "label"), [
    ((2026, 51), "KW 51 · 14.–20.12."),
    ((2026, 53), "KW 53 · 28.12.–3.1."),
    ((2027, 1), "KW 1 · 4.–10.1."),
])
def test_beschriftung(week, label):
    assert logic.week_label(week) == label


@pytest.mark.parametrize(("week", "expected"), [
    ((2026, 51), False), ((2026, 52), True), ((2026, 53), True), ((2027, 1), False), ((2026, 1), True),
])
def test_feiertagswochen(week, expected):
    assert logic.is_holiday_week(week) is expected


def test_veraltet_erst_nach_zwei_wochen():
    # KW 51 endet am 20.12.2026
    assert logic.is_stale((2026, 51), date(2027, 1, 3)) is False
    assert logic.is_stale((2026, 51), date(2027, 1, 4)) is True


@pytest.mark.parametrize(("value", "expected"), [
    (0, "gruen"), (4.94, "gruen"), (4.96, "gelb"), (5, "gelb"), (14.9, "gelb"), (15, "rot"), (99, "rot"),
])
def test_farbe_passt_zur_angezeigten_zahl(value, expected):
    assert logic.level(value, 5, 15) == expected


@pytest.mark.parametrize(("value", "before", "cases", "cases_before", "expected"), [
    (12.0, 10.0, 24, 20, "steigend"),
    (11.9, 10.0, 24, 20, "gleichbleibend"),
    (8.0, 10.0, 16, 20, "fallend"),
    (8.1, 10.0, 16, 20, "gleichbleibend"),
    (6.0, 0.0, 10, 0, "steigend"),
    (2.0, 4.0, 3, 6, None),
    (2.0, 4.0, 4, 6, "fallend"),
])
def test_trend(value, before, cases, cases_before, expected):
    assert logic.trend((2026, 51), value, before, cases, cases_before) == expected


@pytest.mark.parametrize("week", [(2026, 52), (2026, 53), (2027, 1)])
def test_kein_trend_an_und_direkt_nach_feiertagen(week):
    assert logic.trend(week, 20.0, 10.0, 40, 20) is None


def test_trend_nach_den_feiertagen_wieder_da():
    assert logic.trend((2027, 2), 20.0, 10.0, 40, 20) == "steigend"


def test_anstieg_wird_gemeldet():
    found = logic.rises(data((2026, 50), 3.0), data((2026, 51), 6.2), THRESHOLDS, date(2026, 12, 23))
    assert found == [{"region": "oldenburg", "krankheit": "grippe", "stufe": "gelb", "inzidenz": 6.2}]


@pytest.mark.parametrize(("old", "today"), [
    (None, date(2026, 12, 23)),                    # erster Abruf
    (data((2026, 50), 20.0), date(2026, 12, 23)),  # gesunken
    (data((2026, 50), 7.0), date(2026, 12, 23)),   # gleiche Farbe
    (data((2026, 47), 0.0), date(2026, 12, 23)),   # Altstand war schon grau
])
def test_kein_anstieg(old, today):
    assert logic.rises(old, data((2026, 51), 6.2), THRESHOLDS, today) == []
