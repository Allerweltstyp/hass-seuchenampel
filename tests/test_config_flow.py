"""Einrichtung und Schwellen über die Oberfläche."""
import json
from pathlib import Path

from homeassistant.config_entries import SOURCE_USER
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import async_capture_events

DEFAULTS = {
    "corona_gelb": 5, "corona_rot": 15, "grippe_gelb": 5, "grippe_rot": 15,
    "norovirus_gelb": 3, "norovirus_rot": 6, "rsv_gelb": 1, "rsv_rot": 4,
}


async def test_einrichtung_ohne_eingaben(hass, fetch):
    result = await hass.config_entries.flow.async_init("seuchenampel", context={"source": SOURCE_USER})
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Seuchenampel"


async def test_nur_einmal_einrichten(hass, entry, fetch):
    result = await hass.config_entries.flow.async_init("seuchenampel", context={"source": SOURCE_USER})
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "single_instance_allowed"


async def options(hass, entry, **changes):
    result = await hass.config_entries.options.async_init(entry.entry_id)
    defaults = {str(k): k.default() for k in result["data_schema"].schema}
    result = await hass.config_entries.options.async_configure(result["flow_id"], {**defaults, **changes})
    await hass.async_block_till_done()
    return defaults, result


async def test_neue_schwelle_faerbt_um_ohne_nachricht(hass, entry, fetch, freezer):
    freezer.move_to("2026-12-23 11:00:00+00:00")
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    events = async_capture_events(hass, "seuchenampel_farbe_gestiegen")
    defaults, result = await options(hass, entry, corona_rot=10)
    assert defaults == DEFAULTS
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert hass.states.get("sensor.seuchenampel_corona_oldenburg").attributes["stufe"] == "rot"
    assert events == []
    assert (await options(hass, entry))[0]["corona_rot"] == 10


async def test_gelb_muss_unter_rot_liegen(hass, entry, fetch):
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    _, result = await options(hass, entry, rsv_gelb=4)
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"rsv_gelb": "gelb_ueber_rot"}


def test_uebersetzungen_vollstaendig():
    folder = Path(__file__).parents[1] / "custom_components/seuchenampel/translations"

    def keys(node, path=""):
        return {path} if isinstance(node, str) else {k for n, v in node.items() for k in keys(v, f"{path}.{n}")}

    de, en = (json.loads((folder / f"{lang}.json").read_text()) for lang in ("de", "en"))
    assert keys(de) == keys(en)
    assert set(de["options"]["step"]["init"]["data"]) == set(DEFAULTS)
