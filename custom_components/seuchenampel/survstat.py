"""Abfrage von SurvStat, der Meldedatenbank des RKI (SOAP, ohne Anmeldung)."""
from __future__ import annotations

import re
from html import escape
from xml.etree import ElementTree

import aiohttp

from .const import GERMANY, PLACE, REGIONS
from .logic import Data, Week, previous_week, week_label
from .places import PLACES

URL = "https://tools.rki.de/SurvStat/SurvStatWebService.svc"
TIMEOUT = aiohttp.ClientTimeout(total=90)

# So heißen die Krankheiten beim RKI
RKI_NAMES = {
    "corona": "COVID-19",
    "grippe": "Influenza, saisonal",
    "norovirus": "Norovirus-Gastroenteritis",
    "rsv": "RSV (Meldepflicht gemäß IfSG)",
}

_PLACE = "[DeutschlandNodes].[Kreise71Web]"
_STATE = f"{_PLACE}.[FedStateKey71]"
_MEASURES = {"inzidenz": "Incidence", "fallzahl": "Count"}

_NS = "{http://schemas.datacontract.org/2004/07/Rki.SurvStat.WebService.Contracts.Mdx}"
_FILTER = "KeyValueOfFilterCollectionKeyFilterMemberCollectionb2rWaiIW"
_WEEK = re.compile(r"(\d{4})-KW(\d{2})")


class SurvStatError(Exception):
    """SurvStat ist nicht erreichbar oder antwortet anders als erwartet."""


def _place_filter(place: str) -> tuple[str, str, str]:
    """Dimension, Hierarchie und Wert für einen Schlüssel aus PLACES."""
    nuts = PLACES[place][1]
    member = f"{_STATE}.&[{place[:2]}]"
    return _PLACE, _STATE, f"{member}.&[{nuts}].&[{place}]" if nuts else member


def _request(measure: str, year: int, filters: list[tuple[str, str, str]]) -> str:
    year_level = "[ReportingDate].[WeekYear]"
    members = "".join(
        f"<rki:{_FILTER}><rki:Key><rki:DimensionId>{dimension}</rki:DimensionId>"
        f"<rki:HierarchyId>{hierarchy}</rki:HierarchyId></rki:Key>"
        f"<rki:Value><rki:string>{escape(value)}</rki:string></rki:Value></rki:{_FILTER}>"
        for dimension, hierarchy, value in
        [("[ReportingDate]", year_level, f"{year_level}.&[{year}]"), *filters]
    )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<soap:Envelope xmlns:soap="http://www.w3.org/2003/05/soap-envelope"'
        ' xmlns:sur="http://tools.rki.de/SurvStat/"'
        ' xmlns:rki="http://schemas.datacontract.org/2004/07/Rki.SurvStat.WebService.Contracts.Mdx">'
        '<soap:Header xmlns:wsa="http://www.w3.org/2005/08/addressing">'
        f"<wsa:To>{URL}</wsa:To>"
        "<wsa:Action>http://tools.rki.de/SurvStat/SurvStatWebService/GetOlapData</wsa:Action>"
        "</soap:Header><soap:Body><sur:GetOlapData><sur:request>"
        "<rki:ColumnHierarchy>[PathogenOut].[KategorieNz].[Krankheit DE]</rki:ColumnHierarchy>"
        "<rki:Cube>SurvStat</rki:Cube>"
        f"<rki:HierarchyFilters>{members}</rki:HierarchyFilters>"
        "<rki:IncludeNullColumns>false</rki:IncludeNullColumns>"
        "<rki:IncludeNullRows>false</rki:IncludeNullRows>"
        "<rki:IncludeTotalColumn>false</rki:IncludeTotalColumn>"
        "<rki:IncludeTotalRow>false</rki:IncludeTotalRow>"
        "<rki:Language>German</rki:Language>"
        f"<rki:Measures>{measure}</rki:Measures>"
        "<rki:RowHierarchy>[ReportingDate].[YearWeek]</rki:RowHierarchy>"
        "</sur:request></sur:GetOlapData></soap:Body></soap:Envelope>"
    )


def parse(xml: str) -> dict[Week, dict[str, float]]:
    """Werte je Woche und RKI-Krankheitsname; Krankheiten ohne Meldung fehlen."""
    if "<!DOCTYPE" in xml:
        raise SurvStatError("Antwort ist kein SurvStat-Ergebnis")
    try:
        root = ElementTree.fromstring(xml)
        if root.find(f".//{_NS}QueryResults") is None:
            raise SurvStatError("Antwort ist kein SurvStat-Ergebnis")
        names = [column.findtext(f"{_NS}Caption") for column in root.iter(f"{_NS}QueryResultColumn")]
        weeks: dict[Week, dict[str, float]] = {}
        for row in root.iter(f"{_NS}QueryResultRow"):
            match = _WEEK.fullmatch(row.findtext(f"{_NS}Caption") or "")
            if match is None:  # Zeile „Gesamt“
                continue
            cells = [cell.text for cell in row.iterfind(f"{_NS}Values/*")]
            weeks[int(match[1]), int(match[2])] = {
                name: float(text.replace(".", "").replace(",", "."))
                for name, text in zip(names, cells, strict=True)
                if name and text
            }
    except (ElementTree.ParseError, ValueError) as exc:
        raise SurvStatError(f"Antwort nicht lesbar: {exc}") from exc
    return weeks


async def _query(
    session: aiohttp.ClientSession, filters: list[tuple[str, str, str]], measure: str, years: list[int]
) -> dict[Week, dict[str, float]]:
    weeks: dict[Week, dict[str, float]] = {}
    for year in years:
        try:
            async with session.post(
                URL,
                data=_request(measure, year, filters).encode(),
                headers={"Content-Type": "application/soap+xml;charset=utf-8"},
                timeout=TIMEOUT,
            ) as response:
                response.raise_for_status()
                text = await response.text()
        except (aiohttp.ClientError, TimeoutError, UnicodeDecodeError) as exc:
            raise SurvStatError(f"SurvStat nicht erreichbar: {exc!r}") from exc
        weeks.update(parse(text))
    return weeks


async def fetch(session: aiohttp.ClientSession, place: str, week: Week) -> Data:
    """Inzidenz und Fallzahl der Woche und ihrer Vorwoche für den Ort und Deutschland."""
    before = previous_week(week)
    years = sorted({week[0], before[0]})
    values: dict[str, dict[str, dict[str, float]]] = {}
    for region in REGIONS:
        filters = [_place_filter(place)] if region == PLACE else []
        cells: dict[str, dict[str, float]] = {disease: {} for disease in RKI_NAMES}
        for key, measure in _MEASURES.items():
            weeks = await _query(session, filters, measure, years)
            if region == GERMANY:
                # Über das Jahr wird bundesweit jede Krankheit gemeldet. Fehlt ein Name ganz,
                # hat ihn das RKI geändert, und eine 0 wäre eine falsche Entwarnung.
                known = set().union(*weeks.values())
                if missing := set(RKI_NAMES.values()) - known:
                    raise SurvStatError(f"SurvStat kennt nicht: {', '.join(sorted(missing))}")
            elif not weeks:
                raise SurvStatError(f"Keine Daten für {PLACES[place][0]}")
            for suffix, wanted in (("", week), ("_vorwoche", before)):
                # In kleinen Orten gibt es Wochen ganz ohne Meldung, dann fehlt die Zeile
                if wanted not in weeks and region == GERMANY:
                    raise SurvStatError(f"Keine Daten für {week_label(wanted)}")
                for disease, name in RKI_NAMES.items():
                    value = weeks.get(wanted, {}).get(name, 0)
                    cells[disease][key + suffix] = int(value) if key == "fallzahl" else value
        values[region] = cells
    return {"ort": place, "week": list(week), "values": values}
