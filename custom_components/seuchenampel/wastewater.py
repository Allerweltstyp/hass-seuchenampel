"""Viruslast im Abwasser aus der Abwassersurveillance AMELAG des RKI."""
from __future__ import annotations

import asyncio
import csv
import gzip
import io
from collections import defaultdict
from collections.abc import Iterable, Mapping
from datetime import date, timedelta
from math import exp, log
from typing import Any

import aiohttp

from . import logic
from .const import GERMANY, PLACE, SITE_AUTO, SITE_NONE
from .logic import Data

_BASE = "https://raw.githubusercontent.com/robert-koch-institut/Abwassersurveillance_AMELAG/main/"
URL_GERMANY = f"{_BASE}amelag_aggregierte_kurve.tsv"
URL_SITES = f"{_BASE}amelag_einzelstandorte.tsv"  # rund 18 MB gepackt, 60 MB entpackt
TIMEOUT = aiohttp.ClientTimeout(total=300)

# So heißen die Messreihen beim RKI. RSV messen manche Labore nur gemeinsam („A/B“).
_SERIES = {
    "corona": ("SARS-CoV-2",),
    "grippe": ("Influenza A+B",),
    "rsv": ("RSV A+B", "RSV A/B"),
}
# Eine Summe gilt beim RKI schon als unter der Bestimmungsgrenze, wenn nur ein Teil es ist
_PARTS = {"Influenza A+B": ("Influenza A", "Influenza B"), "RSV A+B": ("RSV A", "RSV B")}

_WEEK = timedelta(days=7)
_RECENT = timedelta(days=35)
_STALE_AFTER = timedelta(days=21)
_TREND_FACTOR = 1.3

type _Cells = dict[str, dict[str, Any]]


class WastewaterError(Exception):
    """AMELAG ist nicht erreichbar oder liefert etwas Unerwartetes."""


def _week_end(day: date) -> date:
    """Mittwoch, an dem die Messwoche endet; so fasst auch das RKI zusammen."""
    return day + timedelta(days=(2 - day.weekday()) % 7)


def is_stale(cell: Mapping[str, Any], today: date) -> bool:
    return today - date.fromisoformat(cell["bis"]) > _STALE_AFTER


def level(cell: Mapping[str, Any], limits: tuple[float, float]) -> str:
    return logic.GREEN if cell["unter_grenze"] else logic.level(cell["viruslast"], *limits)


def trend(cell: Mapping[str, Any]) -> str | None:
    """Vergleich mit der Vorwoche; Abwasserwerte schwanken stark, daher erst ab Faktor 1,3."""
    before = cell["viruslast_vorwoche"]
    if not before or cell["unter_grenze"]:
        return None
    now = cell["viruslast"]
    if now >= before * _TREND_FACTOR:
        return logic.RISING
    return logic.FALLING if now * _TREND_FACTOR <= before else logic.STEADY


def rises(
    old: Data | None, new: Data, thresholds: Mapping[str, tuple[float, float]], today: date
) -> list[dict[str, Any]]:
    """Werte, deren Farbe seit dem vorigen Stand auf Gelb oder Rot gestiegen ist."""
    if old is None or old["standort"] != new["standort"]:
        return []
    found = []
    for region, cells in new["values"].items():
        for disease, cell in cells.items():
            before = old["values"][region].get(disease)
            if before is None or is_stale(before, today) or is_stale(cell, today):
                continue
            now = level(cell, thresholds[disease])
            if logic.RANK[now] > logic.RANK[level(before, thresholds[disease])]:
                found.append({
                    "quelle": "abwasser", "region": region, "krankheit": disease,
                    "stufe": now, "viruslast": cell["viruslast"],
                })
    return found


def _cell(value: float, before: float | None, below: bool, end: date) -> dict[str, Any]:
    """Viruslast in Tausend Genkopien je Liter."""
    return {
        "viruslast": value / 1000,
        "viruslast_vorwoche": None if before is None else before / 1000,
        "unter_grenze": below,
        "bis": end.isoformat(),
    }


def parse_germany(lines: Iterable[str]) -> _Cells:
    weeks: dict[str, dict[date, float]] = defaultdict(dict)
    try:
        for row in csv.DictReader(lines, delimiter="\t"):
            if row["viruslast"] != "NA":
                weeks[row["typ"]][date.fromisoformat(row["datum"])] = float(row["viruslast"])
    except (KeyError, TypeError, ValueError) as exc:
        raise WastewaterError(f"Datei nicht lesbar: {exc!r}") from exc
    cells = {}
    for disease, (series, *_) in _SERIES.items():
        if not weeks[series]:
            raise WastewaterError(f"Keine Werte für {series}")
        end = max(weeks[series])
        cells[disease] = _cell(weeks[series][end], weeks[series].get(end - _WEEK), False, end)
    return cells


def _belongs(site: str, place: str) -> bool:
    """„Dortmund-Deusen“ gehört zu Dortmund, „Halle (Saale)“ zu Halle."""
    return site.startswith(place) and not site[len(place):][:1].isalpha()


def parse_sites(lines: Iterable[str], place: str, choice: str, newest: date) -> tuple[str | None, list[str], _Cells]:
    """Gewählte Messstelle, alle zurzeit messenden Messstellen und die Werte der gewählten.

    Bei automatischer Wahl zählt die Messstelle am Ort mit den meisten Einwohnern.
    """
    oldest = (newest - _RECENT).isoformat()
    last = newest.isoformat()
    people: dict[str, int] = {}
    samples: dict[str, list[dict[str, str]]] = defaultdict(list)
    try:
        for row in csv.DictReader(lines, delimiter="\t"):
            if not oldest < row["datum"] <= last or row["viruslast"] == "NA":
                continue
            site = row["standort"]
            people[site] = int(row["einwohner"]) if row["einwohner"].isdecimal() else 0
            if site == choice or (choice == SITE_AUTO and _belongs(site, place)):
                samples[site].append(row)
        if not people:
            raise WastewaterError("Keine aktuellen Messstellen gefunden")
        site = None if choice == SITE_NONE else choice
        if choice == SITE_AUTO:
            site = max(samples, key=lambda name: (people[name], name), default=None)
        return site, sorted(people), _site_cells(samples[site]) if site else {}
    except (KeyError, TypeError, ValueError, AttributeError) as exc:
        raise WastewaterError(f"Datei nicht lesbar: {exc!r}") from exc


def _site_cells(rows: list[dict[str, str]]) -> _Cells:
    logs: dict[str, dict[date, list[float]]] = defaultdict(lambda: defaultdict(list))
    detected: set[tuple[str, date]] = set()
    for row in rows:
        end = _week_end(date.fromisoformat(row["datum"]))
        if (value := float(row["viruslast"])) > 0:
            logs[row["typ"]][end].append(log(value))
        if row["unter_bg"] != "ja":
            detected.add((row["typ"], end))
    cells = {}
    for disease, names in _SERIES.items():
        series = max(names, key=lambda name: max(logs[name], default=date.min))
        if not logs[series]:
            continue
        # Mittel auf der logarithmischen Skala, damit ein Ausreißer nicht die Woche bestimmt
        means = {end: exp(sum(values) / len(values)) for end, values in logs[series].items()}
        end = max(means)
        below = not any((part, end) in detected for part in _PARTS.get(series, (series,)))
        cells[disease] = _cell(means[end], means.get(end - _WEEK), below, end)
    return cells


async def _get(session: aiohttp.ClientSession, url: str) -> bytes:
    """Datei gepackt laden, damit das Entpacken nicht Home Assistant aufhält."""
    try:
        async with session.get(
            url, headers={"Accept-Encoding": "gzip"}, timeout=TIMEOUT, auto_decompress=False
        ) as response:
            response.raise_for_status()
            return await response.read()
    except (aiohttp.ClientError, TimeoutError) as exc:
        raise WastewaterError(f"Abwasserdaten nicht erreichbar: {exc!r}") from exc


def _lines(content: bytes) -> Iterable[str]:
    raw = io.BytesIO(content)
    packed = content[:2] == b"\x1f\x8b"
    return io.TextIOWrapper(gzip.GzipFile(fileobj=raw) if packed else raw, encoding="utf-8")


def _read(parse: Any, content: bytes, *args: Any) -> Any:
    try:
        return parse(_lines(content), *args)
    except (OSError, EOFError, UnicodeDecodeError, csv.Error) as exc:
        raise WastewaterError(f"Datei nicht lesbar: {exc!r}") from exc


async def fetch(session: aiohttp.ClientSession, place: str, choice: str, known: Data | None) -> Data:
    """Neuester Stand für die Messstelle und Deutschland.

    Die kleine Deutschland-Datei zeigt, ob das RKI neue Werte veröffentlicht hat.
    Nur dann wird die große Datei mit allen Messstellen geladen.
    """
    germany = await asyncio.to_thread(_read, parse_germany, await _get(session, URL_GERMANY))
    if known and known["values"][GERMANY] == germany:
        return known
    newest = max(date.fromisoformat(cell["bis"]) for cell in germany.values())
    # Eine einmal gefundene Messstelle behalten, auch wenn sie eine Zeit lang nicht misst
    if known and known["standort"]:
        choice = known["standort"]
    site, sites, local = await asyncio.to_thread(
        _read, parse_sites, await _get(session, URL_SITES), place, choice, newest
    )
    before = known["values"][PLACE] if known else {}
    return {"standort": site, "standorte": sites, "values": {PLACE: {**before, **local}, GERMANY: germany}}
