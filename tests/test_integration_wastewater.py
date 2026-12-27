"""Abwassersensoren, Ausfälle und Nachricht mit echtem Home Assistant."""
from datetime import timedelta

import pytest
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import async_capture_events, async_fire_time_changed

from custom_components.seuchenampel.wastewater import WastewaterError
from tests.helpers import example_wastewater

EVENT = "seuchenampel_farbe_gestiegen"
LOCAL = "sensor.seuchenampel_abwasser_grippe_oldenburg"


@pytest.fixture(autouse=True)
def prepared(freezer, fetch, fetch_wastewater):
    freezer.move_to("2026-12-23 11:00:00+00:00")
    fetch_wastewater.side_effect = None
    fetch_wastewater.return_value = example_wastewater()


async def setup(hass, entry):
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)


async def later(hass, freezer, **delta):
    freezer.tick(timedelta(**delta))
    async_fire_time_changed(hass, dt_util.utcnow())
    await hass.async_block_till_done(wait_background_tasks=True)


async def test_sechs_weitere_sensoren_ohne_norovirus(hass, entry, fetch_wastewater):
    await setup(hass, entry)
    assert len(hass.states.async_entity_ids("sensor")) == 14
    assert fetch_wastewater.await_args.args[1:] == ("Oldenburg", "auto", None)
    state = hass.states.get(LOCAL)
    assert state.state == "13.4"
    expected = {"quelle": "abwasser", "region": "ort", "ort": "Oldenburg", "krankheit": "grippe", "stufe": "gelb",
                "trend": "fallend", "bis": "2026-12-16", "woche_text": "Woche bis 16.12.", "veraltet": False,
                "unter_bestimmungsgrenze": False, "gelb_ab": 6, "rot_ab": 15}
    assert expected.items() <= state.attributes.items()
    assert hass.states.get("sensor.seuchenampel_abwasser_grippe_deutschland").attributes["stufe"] == "rot"


async def test_ausfall_beim_ersten_abruf_wird_nachgeholt(hass, entry, freezer, fetch_wastewater):
    fetch_wastewater.side_effect = WastewaterError("nicht erreichbar")
    await setup(hass, entry)
    assert len(hass.states.async_entity_ids("sensor")) == 8
    fetch_wastewater.side_effect = None
    await later(hass, freezer, hours=13)
    assert hass.states.get(LOCAL).state == "13.4"


async def test_neustart_ohne_netz_und_veraltet(hass, entry, freezer, fetch_wastewater):
    await setup(hass, entry)
    await hass.config_entries.async_unload(entry.entry_id)
    fetch_wastewater.side_effect = WastewaterError("nicht erreichbar")
    await setup(hass, entry)
    assert hass.states.get(LOCAL).state == "13.4"
    await later(hass, freezer, days=15)
    assert hass.states.get(LOCAL).attributes["stufe"] == "grau"


async def test_nachricht_und_eigene_schwelle(hass, entry, freezer, fetch_wastewater):
    hass.config_entries.async_update_entry(entry, options={"ort": "03403", "abwasser_grippe_rot": 12})
    events = async_capture_events(hass, EVENT)
    fetch_wastewater.return_value = example_wastewater("2026-12-09", ort_grippe=2.0)
    await setup(hass, entry)
    assert events == []
    fetch_wastewater.return_value = example_wastewater()
    await later(hass, freezer, hours=13)
    [event] = events
    assert event.data["text"] == "Oldenburg: Grippe im Abwasser ist jetzt rot (13,4 Tsd. Genkopien je Liter)."


async def test_andere_messstelle_ersetzt_nur_die_abwassersensoren(hass, entry, fetch_wastewater):
    await setup(hass, entry)
    fetch_wastewater.return_value = example_wastewater(site="Kiel")
    hass.config_entries.async_update_entry(entry, options={"ort": "03403", "messstelle": "Kiel"})
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert hass.states.get("sensor.seuchenampel_abwasser_grippe_kiel")
    assert hass.states.get(LOCAL) is None
    assert hass.states.get("sensor.seuchenampel_grippe_oldenburg")
    assert len(hass.states.async_entity_ids("sensor")) == 14


async def test_ort_ohne_messstelle(hass, entry, fetch_wastewater):
    data = example_wastewater(site=None)
    data["values"]["ort"] = {}
    fetch_wastewater.return_value = data
    await setup(hass, entry)
    assert len(hass.states.async_entity_ids("sensor")) == 11


async def test_entfernen_raeumt_auf(hass, entry, hass_storage):
    await setup(hass, entry)
    assert "seuchenampel.abwasser" in hass_storage
    await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()
    assert "seuchenampel.abwasser" not in hass_storage
