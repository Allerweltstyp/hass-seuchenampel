"""Sensoren, Ausfälle und Anstiegs-Ereignis mit echtem Home Assistant."""
from datetime import timedelta

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import EVENT_HOMEASSISTANT_STARTED
from homeassistant.core import CoreState
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_capture_events,
    async_fire_time_changed,
)

from custom_components.seuchenampel.survstat import SurvStatError
from tests.helpers import example

EVENT = "seuchenampel_farbe_gestiegen"


@pytest.fixture(autouse=True)
def mittwoch(freezer):
    freezer.move_to("2026-12-23 11:00:00+00:00")


async def setup(hass, entry):
    result = await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return result


async def later(hass, freezer, **delta):
    freezer.tick(timedelta(**delta))
    async_fire_time_changed(hass, dt_util.utcnow())
    await hass.async_block_till_done(wait_background_tasks=True)


async def test_acht_sensoren(hass, entry, fetch):
    assert await setup(hass, entry)
    assert len(hass.states.async_entity_ids("sensor")) == 8
    assert fetch.await_args.args[1:] == ("03403", (2026, 51))
    state = hass.states.get("sensor.seuchenampel_grippe_deutschland")
    assert state.state == "15.1"
    assert state.attributes["stufe"] == "rot"
    assert state.attributes["trend"] == "steigend"
    assert (state.attributes["gelb_ab"], state.attributes["rot_ab"]) == (5, 15)
    assert state.attributes["fallzahl"] == 12640
    assert state.attributes["region"] == "deutschland"
    assert state.attributes["ort"] == "Deutschland"
    assert state.attributes["krankheit"] == "grippe"
    assert state.attributes["woche"] == "2026-W51"
    assert state.attributes["woche_text"] == "KW 51 · 14.–20.12."
    assert state.attributes["feiertage"] is False
    assert state.attributes["veraltet"] is False
    local = hass.states.get("sensor.seuchenampel_corona_oldenburg").attributes
    assert (local["stufe"], local["region"], local["ort"]) == ("gelb", "ort", "Oldenburg")
    assert hass.states.get("sensor.seuchenampel_rsv_oldenburg").state in ("0", "0.0")


async def test_feiertagswoche(hass, entry, fetch, freezer):
    freezer.move_to("2026-12-30 11:00:00+00:00")
    fetch.return_value = example((2026, 52))
    await setup(hass, entry)
    state = hass.states.get("sensor.seuchenampel_grippe_deutschland")
    assert state.attributes["feiertage"] is True
    assert state.attributes["trend"] is None


async def test_ausfall_behaelt_die_letzten_werte(hass, entry, fetch, freezer):
    await setup(hass, entry)
    fetch.side_effect = SurvStatError("nicht erreichbar")
    await later(hass, freezer, hours=13)
    assert fetch.await_count == 2
    state = hass.states.get("sensor.seuchenampel_grippe_deutschland")
    assert (state.state, state.attributes["stufe"]) == ("15.1", "rot")


async def test_neustart_ohne_netz_zeigt_gespeicherte_werte(hass, entry, fetch):
    await setup(hass, entry)
    await hass.config_entries.async_unload(entry.entry_id)
    fetch.side_effect = SurvStatError("nicht erreichbar")
    assert await setup(hass, entry)
    assert hass.states.get("sensor.seuchenampel_grippe_deutschland").state == "15.1"


async def test_ohne_gespeicherte_werte_wird_die_einrichtung_wiederholt(hass, entry, fetch):
    fetch.side_effect = SurvStatError("nicht erreichbar")
    await setup(hass, entry)
    assert entry.state is ConfigEntryState.SETUP_RETRY


async def test_veraltete_daten_werden_grau(hass, entry, fetch, freezer):
    await setup(hass, entry)
    fetch.side_effect = SurvStatError("nicht erreichbar")
    await later(hass, freezer, days=13)
    state = hass.states.get("sensor.seuchenampel_grippe_deutschland")
    assert state.state == "15.1"
    assert state.attributes["stufe"] == "grau"
    assert state.attributes["veraltet"] is True
    assert state.attributes["trend"] is None


async def test_anstieg_meldet_alles_in_einem_ereignis(hass, entry, fetch, freezer):
    events = async_capture_events(hass, EVENT)
    fetch.return_value = example((2026, 51), ort_grippe=3.0, deutschland_grippe=9.0)
    await setup(hass, entry)
    assert events == []
    fetch.return_value = example()
    await later(hass, freezer, hours=13)
    assert len(events) == 1
    assert events[0].data["text"] == (
        "Oldenburg: Grippe ist jetzt gelb (6,2 je 100.000).\n"
        "Deutschland: Grippe ist jetzt rot (15,1 je 100.000)."
    )
    assert [a["stufe"] for a in events[0].data["anstiege"]] == ["gelb", "rot"]
    await later(hass, freezer, hours=13)
    assert len(events) == 1


async def test_anstieg_beim_start_wartet_auf_die_automationen(hass, entry, fetch):
    fetch.return_value = example((2026, 50), ort_grippe=3.0)
    await setup(hass, entry)
    await hass.config_entries.async_unload(entry.entry_id)
    events = async_capture_events(hass, EVENT)
    hass.set_state(CoreState.starting)
    fetch.return_value = example()
    await setup(hass, entry)
    assert events == []
    hass.set_state(CoreState.running)
    hass.bus.async_fire(EVENT_HOMEASSISTANT_STARTED)
    await hass.async_block_till_done()
    assert len(events) == 1


async def test_anderer_ort_ersetzt_die_sensoren_ohne_falsche_nachricht(hass, entry, fetch):
    events = async_capture_events(hass, EVENT)
    fetch.return_value = example(ort_corona=0.0)
    await setup(hass, entry)
    fetch.return_value = example(ort="03451", ort_corona=20.0)
    hass.config_entries.async_update_entry(entry, options={"ort": "03451"})
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get("sensor.seuchenampel_corona_landkreis_ammerland").state == "20.0"
    assert hass.states.get("sensor.seuchenampel_corona_oldenburg") is None
    assert len(hass.states.async_entity_ids("sensor")) == 8
    assert events == []


async def test_anderer_ort_zeigt_nie_die_alten_zahlen(hass, entry, fetch):
    await setup(hass, entry)
    fetch.side_effect = SurvStatError("nicht erreichbar")
    hass.config_entries.async_update_entry(entry, options={"ort": "03451"})
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.SETUP_RETRY


async def test_update_von_1_0_behaelt_sensoren_schwellen_und_daten(hass, fetch, hass_storage):
    old = example(ort_grippe=3.0)
    del old["ort"]
    old["values"]["oldenburg"] = old["values"].pop("ort")
    hass_storage["seuchenampel"] = {"version": 1, "minor_version": 1, "key": "seuchenampel", "data": old}
    entry = MockConfigEntry(domain="seuchenampel", options={"corona_rot": 10}, version=1, minor_version=1)
    entry.add_to_hass(hass)
    registry = er.async_get(hass)
    for place in ("oldenburg", "deutschland"):
        registry.async_get_or_create("sensor", "seuchenampel", f"seuchenampel_corona_{place}",
                                     config_entry=entry, suggested_object_id=f"meine_{place}")
    events = async_capture_events(hass, EVENT)
    assert await setup(hass, entry)
    assert entry.options == {"ort": "03403", "corona_rot": 10}
    assert hass.states.get("sensor.meine_oldenburg").attributes["stufe"] == "rot"
    assert hass.states.get("sensor.meine_deutschland").state == "14.1"
    assert len(hass.states.async_entity_ids("sensor")) == 8
    assert [a["krankheit"] for a in events[0].data["anstiege"]] == ["grippe"]
