"""RKI-Abfrage, geprüft an echten Antworten vom 23.12.2026."""
from pathlib import Path

import aiohttp
import pytest
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from custom_components.seuchenampel import survstat
from custom_components.seuchenampel.survstat import SurvStatError

FIXTURES = Path(__file__).parent / "fixtures"


def fixture(region, measure):
    return (FIXTURES / f"{region}_{measure}_2026.xml").read_text()


class Rki:
    """Beantwortet Abfragen wie der RKI-Dienst und merkt sie sich."""

    def __init__(self, change=lambda xml: xml):
        self.requests = []
        self.change = change

    async def __call__(self, method, url, data):
        body = data.decode()
        self.requests.append(body)
        region = "oldenburg" if "[FedStateKey71].&amp;" in body else "deutschland"
        measure = "incidence" if "<rki:Measures>Incidence<" in body else "count"
        return self.change(fixture(region, measure))


@pytest.fixture
def rki(aioclient_mock):
    from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMockResponse

    def install(change=lambda xml: xml):
        service = Rki(change)

        async def answer(method, url, data):
            return AiohttpClientMockResponse(method, url, text=await service(method, url, data))

        aioclient_mock.post(survstat.URL, side_effect=answer)
        return service

    return install


def test_antwort_lesen():
    weeks = survstat.parse(fixture("deutschland", "incidence"))
    assert weeks[(2026, 51)]["Influenza, saisonal"] == 15.12
    assert (2026, 50) in weeks


def test_leere_zelle_fehlt():
    weeks = survstat.parse(fixture("oldenburg", "count"))
    assert weeks[(2026, 51)]["COVID-19"] == 24
    assert "RSV (Meldepflicht gemäß IfSG)" not in weeks[(2026, 51)]


def test_tausenderpunkt():
    xml = fixture("deutschland", "incidence").replace(">15,12<", ">1.234,5<")
    assert survstat.parse(xml)[(2026, 51)]["Influenza, saisonal"] == 1234.5


@pytest.mark.parametrize("text", [
    "<html><body>Wartungsarbeiten</body></html>", "kein XML", "", "<a/>",
    "<!DOCTYPE x [<!ENTITY e 'e'>]><x>&e;</x>",
])
def test_unbrauchbare_antwort(text):
    with pytest.raises(SurvStatError):
        survstat.parse(text)


async def test_abruf(hass, rki):
    rki()
    data = await survstat.fetch(async_get_clientsession(hass), "03403", (2026, 51))
    assert data["week"] == [2026, 51]
    assert data["ort"] == "03403"
    assert data["values"]["deutschland"]["grippe"] == {
        "inzidenz": 15.12, "fallzahl": 12640, "inzidenz_vorwoche": 9.7, "fallzahl_vorwoche": 8109,
    }
    assert data["values"]["ort"]["corona"] == {
        "inzidenz": 13.59, "fallzahl": 24, "inzidenz_vorwoche": 17.55, "fallzahl_vorwoche": 31,
    }


async def test_keine_meldung_in_oldenburg_ist_null(hass, rki):
    rki()
    data = await survstat.fetch(async_get_clientsession(hass), "03403", (2026, 51))
    assert data["values"]["ort"]["rsv"]["inzidenz"] == 0
    assert data["values"]["ort"]["rsv"]["fallzahl"] == 0


async def test_umbenannte_krankheit_ist_ein_fehler(hass, rki):
    rki(lambda xml: xml.replace("Influenza, saisonal", "Grippe (neu)"))
    with pytest.raises(SurvStatError, match="Influenza"):
        await survstat.fetch(async_get_clientsession(hass), "03403", (2026, 51))


async def test_fehlende_woche_ist_ein_fehler(hass, rki):
    rki(lambda xml: xml.replace("2026-KW51", "2026-KW40"))
    with pytest.raises(SurvStatError, match="KW 51"):
        await survstat.fetch(async_get_clientsession(hass), "03403", (2026, 51))


async def test_erste_woche_fragt_zwei_jahre_ab(hass, rki):
    service = rki(lambda xml: xml.replace("2026-KW51", "2027-KW01").replace("2026-KW50", "2026-KW53"))
    data = await survstat.fetch(async_get_clientsession(hass), "03403", (2027, 1))
    years = {y for y in ("2025", "2026", "2027") if any(f"[WeekYear].&amp;[{y}]" in r for r in service.requests)}
    assert years == {"2026", "2027"}
    assert data["values"]["deutschland"]["grippe"]["inzidenz_vorwoche"] == 9.7


@pytest.mark.parametrize("failure", [{"status": 500}, {"exc": TimeoutError()}, {"exc": aiohttp.ClientError()}])
async def test_dienst_nicht_erreichbar(hass, aioclient_mock, failure):
    aioclient_mock.post(survstat.URL, **failure)
    with pytest.raises(SurvStatError):
        await survstat.fetch(async_get_clientsession(hass), "03403", (2026, 51))


async def test_woche_ganz_ohne_rsv_im_sommer_ist_kein_fehler(hass, rki):
    # KW 34/2026: bundesweit so gut wie keine RSV-Meldung
    rki(lambda xml: xml.replace(">0,56<", "><").replace(">471<", "><"))
    data = await survstat.fetch(async_get_clientsession(hass), "03403", (2026, 51))
    assert data["values"]["deutschland"]["rsv"]["inzidenz"] == 0
    assert data["values"]["deutschland"]["rsv"]["fallzahl"] == 0


EMPTY = "<b:Columns/><b:QueryResults/>"


def without_rows(xml):
    start, end = xml.index("<b:Columns>"), xml.index("</b:QueryResults>") + len("</b:QueryResults>")
    return xml[:start] + EMPTY + xml[end:]


async def test_woche_ganz_ohne_meldung_in_kleinem_ort_ist_null(hass, rki):
    # Zweibrücken: in KW 41/2026 keine einzige meldepflichtige Krankheit, die Zeile fehlt
    rki(lambda xml: xml if "12640" in xml or "15,12" in xml else xml.replace("2026-KW51", "2026-KW40"))
    data = await survstat.fetch(async_get_clientsession(hass), "07320", (2026, 51))
    assert data["values"]["ort"]["corona"]["inzidenz"] == 0
    assert data["values"]["ort"]["corona"]["fallzahl_vorwoche"] == 31


async def test_ort_ohne_jede_zeile_ist_ein_fehler(hass, rki):
    rki(lambda xml: xml if "12640" in xml or "15,12" in xml else without_rows(xml))
    with pytest.raises(SurvStatError, match="Zweibrücken"):
        await survstat.fetch(async_get_clientsession(hass), "07320", (2026, 51))


def test_leeres_ergebnis_ist_lesbar():
    assert survstat.parse(without_rows(fixture("oldenburg", "count"))) == {}


@pytest.mark.parametrize(("place", "member"), [
    ("03403", ".&amp;[03].&amp;[DE94].&amp;[03403]"),
    ("03451", ".&amp;[03].&amp;[DE94].&amp;[03451]"),
    ("11", "[FedStateKey71].&amp;[11]<"),
])
async def test_abfrage_gilt_dem_gewaehlten_ort(hass, rki, place, member):
    service = rki()
    await survstat.fetch(async_get_clientsession(hass), place, (2026, 51))
    assert sum(member in request for request in service.requests) == 2
