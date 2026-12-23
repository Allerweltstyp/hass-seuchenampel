"""Wochen, Farben und Trend, unabhängig von Home Assistant."""
from __future__ import annotations

from collections.abc import Mapping
from datetime import date, timedelta
from typing import Any

type Week = tuple[int, int]  # ISO-Jahr und Kalenderwoche, wie die RKI-Meldewoche
type Data = dict[str, Any]

GREEN, YELLOW, RED, GREY = "gruen", "gelb", "rot", "grau"
RISING, STEADY, FALLING = "steigend", "gleichbleibend", "fallend"

_RANK = {GREEN: 0, YELLOW: 1, RED: 2}
_WEDNESDAY = 2
_STALE_AFTER = timedelta(days=14)
_TREND_MIN_CASES = 10
_TREND_MIN_CHANGE = 0.2


def _monday(week: Week) -> date:
    return date.fromisocalendar(*week, 1)


def _week_of(day: date) -> Week:
    year, week, _ = day.isocalendar()
    return year, week


def shown_week(today: date) -> Week:
    """Letzte abgeschlossene Woche; montags und dienstags noch die davor."""
    weeks_back = 1 if today.weekday() >= _WEDNESDAY else 2
    return _week_of(today - timedelta(weeks=weeks_back))


def previous_week(week: Week) -> Week:
    return _week_of(_monday(week) - timedelta(days=1))


def week_label(week: Week) -> str:
    first = _monday(week)
    last = first + timedelta(days=6)
    start = f"{first.day}." if first.month == last.month else f"{first.day}.{first.month}."
    return f"KW {week[1]} · {start}–{last.day}.{last.month}."


def is_holiday_week(week: Week) -> bool:
    """Enthält die Woche den 25. Dezember oder den 1. Januar?"""
    days = (_monday(week) + timedelta(days=i) for i in range(7))
    return any((day.month, day.day) in ((12, 25), (1, 1)) for day in days)


def is_stale(week: Week, today: date) -> bool:
    return today - (_monday(week) + timedelta(days=6)) > _STALE_AFTER


def level(value: float, yellow: float, red: float) -> str:
    """Farbe zur Zahl, so gerundet wie sie angezeigt wird."""
    shown = round(value, 1)
    if shown >= red:
        return RED
    return YELLOW if shown >= yellow else GREEN


def trend(week: Week, value: float, before: float, cases: int, cases_before: int) -> str | None:
    """Vergleich mit der Vorwoche; None, wenn er nichts aussagen würde."""
    if is_holiday_week(week) or is_holiday_week(previous_week(week)):
        return None
    if cases + cases_before < _TREND_MIN_CASES:
        return None
    if not before:
        return RISING
    change = round((value - before) / before, 6)
    if change >= _TREND_MIN_CHANGE:
        return RISING
    return FALLING if change <= -_TREND_MIN_CHANGE else STEADY


def rises(
    old: Data | None, new: Data, thresholds: Mapping[str, tuple[float, float]], today: date
) -> list[dict[str, Any]]:
    """Werte, deren Farbe gegenüber dem vorigen Abruf auf Gelb oder Rot gestiegen ist.

    Beide Stände werden mit denselben Schwellen bewertet, damit geänderte
    Einstellungen nicht als Anstieg zählen.
    """
    if old is None or is_stale(tuple(old["week"]), today):
        return []
    found = []
    for region, diseases in new["values"].items():
        for disease, cell in diseases.items():
            limits = thresholds[disease]
            now = level(cell["inzidenz"], *limits)
            before = level(old["values"][region][disease]["inzidenz"], *limits)
            if _RANK[now] > _RANK[before]:
                found.append(
                    {"region": region, "krankheit": disease, "stufe": now, "inzidenz": cell["inzidenz"]}
                )
    return found
