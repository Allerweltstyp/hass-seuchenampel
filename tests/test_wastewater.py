"""Abwasserdaten: Auswertung echter RKI-Ausschnitte, Farben, Trend und Anstieg."""
import gzip
from datetime import date
from pathlib import Path

import aiohttp
import pytest

from custom_components.seuchenampel import wastewater as ww
from custom_components.seuchenampel.const import DEFAULT_WASTEWATER_THRESHOLDS as LIMITS
from tests.helpers import example_wastewater

FIXTURES = Path(__file__).parent / "fixtures"
GERMANY = (FIXTURES / "amelag_deutschland.tsv").read_text(encoding="utf-8")
SITES = (FIXTURES / "amelag_standorte.tsv").read_text(encoding="utf-8")
NEWEST = date(2026, 12, 16)
TODAY = date(2026, 12, 27)
fetch = ww.fetch  # vor dem Ersatz durch die Testvorbereitung merken


def sites(place="Oldenburg", choice="auto", text=SITES):
    return ww.parse_sites(text.splitlines(), place, choice, NEWEST)


def test_deutschland():
    cells = ww.parse_germany(GERMANY.splitlines())
    assert set(cells) == {"corona", "grippe", "rsv"}
    assert cells["grippe"] == {
        "viruslast": pytest.approx(20.3344), "viruslast_vorwoche": pytest.approx(13.50451),
        "unter_grenze": False, "bis": "2026-12-16"}


def test_oldenburg_mittelt_die_proben_der_woche():
    site, names, cells = sites()
    assert site == "Oldenburg"
    assert names == ["Dortmund-Deusen", "Dortmund-Scharnhorst", "Kiel", "Oldenburg"]
    assert cells["corona"]["viruslast"] == pytest.approx((333.4328 * 441.4755) ** 0.5, rel=1e-4)
    assert cells["corona"]["viruslast_vorwoche"] == pytest.approx((256.1137 * 223.9563) ** 0.5, rel=1e-4)
    assert cells["corona"]["bis"] == "2026-12-16"


def test_nachweis_eines_untertyps_zaehlt():
    """Beim RKI gilt die Summe schon als unter der Grenze, wenn nur Influenza B fehlt."""
    assert sites()[2]["grippe"]["unter_grenze"] is False
    nothing = "\n".join(line.removesuffix("nein") + "ja" if line.startswith("Oldenburg") and line.endswith("nein")
                        else line for line in SITES.splitlines())
    cell = sites(text=nothing)[2]["grippe"]
    assert cell["unter_grenze"] is True
    assert ww.level(cell, (6, 15)) == "gruen"


@pytest.mark.parametrize(("place", "choice", "expected"), [
    ("Dortmund", "auto", "Dortmund-Deusen"),  # mehr Einwohner als Scharnhorst
    ("Dortmund", "Dortmund-Scharnhorst", "Dortmund-Scharnhorst"),
    ("Landkreis Oldenburg", "auto", None),
    ("Landkreis Ammerland", "Oldenburg", "Oldenburg"),
    ("Olden", "auto", None),
    ("Oldenburg", "keine", None),
])
def test_messstelle(place, choice, expected):
    site, names, cells = sites(place, choice)
    assert site == expected
    assert len(names) == 4
    assert bool(cells) == bool(expected)


@pytest.mark.parametrize("text", ["", "<html>", "standort\tdatum\nOldenburg\t2026-12-16", SITES.replace("2026-", "2025-")])
def test_unerwarteter_inhalt(text):
    with pytest.raises(ww.WastewaterError):
        sites(text=text)
    with pytest.raises(ww.WastewaterError):
        ww.parse_germany("" if "2025-" in text else text.splitlines())


def cell(now, before=None, below=False, end="2026-12-16"):
    return {"viruslast": now, "viruslast_vorwoche": before, "unter_grenze": below, "bis": end}


@pytest.mark.parametrize(("now", "before", "below", "expected"), [
    (13, 10, False, "steigend"), (12.9, 10, False, "gleichbleibend"), (10, 13, False, "fallend"),
    (10, None, False, None), (1.9, 1.9, True, None),
])
def test_trend(now, before, below, expected):
    assert ww.trend(cell(now, before, below)) == expected


def test_veraltet_nach_drei_wochen():
    assert not ww.is_stale(cell(1), date(2027, 1, 6))
    assert ww.is_stale(cell(1), date(2027, 1, 7))


def test_anstieg():
    old = example_wastewater("2026-12-09", ort_grippe=2.0)
    [rise] = ww.rises(old, example_wastewater(), LIMITS, TODAY)
    assert rise == {"quelle": "abwasser", "region": "ort", "krankheit": "grippe", "stufe": "gelb", "viruslast": 13.4}
    assert ww.rises(None, example_wastewater(), LIMITS, TODAY) == []
    assert ww.rises(example_wastewater(), example_wastewater(), LIMITS, TODAY) == []
    assert ww.rises(old, example_wastewater(site="Kiel"), LIMITS, TODAY) == []
    assert ww.rises(old, example_wastewater(), LIMITS, date(2027, 2, 1)) == []


class Response:
    def __init__(self, body):
        self.body = body

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_):
        return None

    def raise_for_status(self):
        if isinstance(self.body, Exception):
            raise self.body

    async def read(self):
        return self.body


class Session:
    def __init__(self, germany=GERMANY, places=SITES, pack=gzip.compress):
        self.bodies = {ww.URL_GERMANY: germany, ww.URL_SITES: places}
        self.pack, self.calls = pack, []

    def get(self, url, **_):
        self.calls.append(url)
        body = self.bodies[url]
        return Response(self.pack(body.encode()) if isinstance(body, str) else body)


@pytest.mark.parametrize("pack", [gzip.compress, bytes])
async def test_abruf_gepackt_und_ungepackt(pack):
    data = await fetch(Session(pack=pack), "Oldenburg", "auto", None)
    assert data["standort"] == "Oldenburg"
    assert set(data["values"]["ort"]) == set(data["values"]["deutschland"]) == {"corona", "grippe", "rsv"}


async def test_grosse_datei_nur_bei_neuen_werten():
    known = await fetch(Session(), "Oldenburg", "auto", None)
    session = Session()
    assert await fetch(session, "Oldenburg", "auto", known) is known
    assert session.calls == [ww.URL_GERMANY]
    changed = Session(GERMANY.replace("229840.2", "229999.9"))
    assert (await fetch(changed, "Oldenburg", "auto", known))["values"]["deutschland"]["corona"]["viruslast"] == pytest.approx(229.9999)
    assert changed.calls == [ww.URL_GERMANY, ww.URL_SITES]


async def test_messstelle_pausiert():
    """Die letzten Werte bleiben stehen und werden später grau."""
    known = await fetch(Session(), "Oldenburg", "auto", None)
    without = "\n".join(line for line in SITES.splitlines() if not line.startswith("Oldenburg"))
    data = await fetch(Session(GERMANY.replace("229840.2", "1"), without), "Oldenburg", "auto", known)
    assert data["standort"] == "Oldenburg"
    assert data["values"]["ort"] == known["values"]["ort"]


@pytest.mark.parametrize("body", [
    aiohttp.ClientError("weg"), TimeoutError(), b"\x1f\x8bkaputt", gzip.compress(SITES.encode())[:500], b"\xff\xfe",
])
async def test_fehler_beim_abruf(body):
    with pytest.raises(ww.WastewaterError):
        await fetch(Session(places=body), "Oldenburg", "auto", None)
    with pytest.raises(ww.WastewaterError):
        await fetch(Session(germany=body), "Oldenburg", "auto", None)
