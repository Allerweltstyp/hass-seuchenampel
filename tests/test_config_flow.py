"""Einrichtung und Schwellen über die Oberfläche."""
import json
from pathlib import Path

from homeassistant.config_entries import SOURCE_USER
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import async_capture_events

from tests.helpers import example_wastewater

DEFAULTS = {
    "ort": "03403",
    "corona_gelb": 5, "corona_rot": 15, "grippe_gelb": 5, "grippe_rot": 15,
    "norovirus_gelb": 3, "norovirus_rot": 6, "rsv_gelb": 1, "rsv_rot": 4,
    "messstelle": "auto", "abwasser_corona_gelb": 100, "abwasser_corona_rot": 250,
    "abwasser_grippe_gelb": 6, "abwasser_grippe_rot": 15, "abwasser_rsv_gelb": 5, "abwasser_rsv_rot": 25,
}


async def test_ort_bei_der_einrichtung_waehlen(hass, fetch):
    result = await hass.config_entries.flow.async_init("seuchenampel", context={"source": SOURCE_USER})
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"ort": "03451"})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Seuchenampel"
    assert result["options"] == {"ort": "03451"}


async def test_nur_einmal_einrichten(hass, entry, fetch):
    result = await hass.config_entries.flow.async_init("seuchenampel", context={"source": SOURCE_USER})
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "single_instance_allowed"


async def options(hass, entry, **changes):
    result = await hass.config_entries.options.async_init(entry.entry_id)
    schema = dict(result["data_schema"].schema)
    part = schema.pop("abwasser").schema.schema
    defaults = {str(k): k.default() for k in (*schema, *part)}
    values = {**defaults, **changes}
    user_input = {str(k): values[k] for k in schema} | {"abwasser": {str(k): values[k] for k in part}}
    result = await hass.config_entries.options.async_configure(result["flow_id"], user_input)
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
    step = de["options"]["step"]["init"]
    assert set(step["data"]) | set(step["sections"]["abwasser"]["data"]) == set(DEFAULTS)


async def test_auswahl_ist_nach_namen_sortiert_und_vollstaendig(hass, fetch):
    result = await hass.config_entries.flow.async_init("seuchenampel", context={"source": SOURCE_USER})
    choices = result["data_schema"].schema["ort"].config["options"]
    labels = [c["label"] for c in choices]
    assert "Paderborn (Kreis)" in labels
    assert len(choices) == 412
    assert {"value": "03403", "label": "Oldenburg"} in choices
    assert {"value": "03458", "label": "Oldenburg (Landkreis)"} in choices
    assert labels.index("Ahrweiler (Landkreis)") < labels.index("Zwickau (Landkreis)")
    assert labels.index("Oldenburg (Landkreis)") - labels.index("Oldenburg") == 1


async def test_ort_in_den_einstellungen_wechseln(hass, entry, fetch):
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    await options(hass, entry, ort="11")
    assert fetch.await_args.args[1] == "11"
    assert hass.states.get("sensor.seuchenampel_corona_berlin")


async def test_abwasser_schwelle_gelb_unter_rot(hass, entry, fetch):
    await hass.config_entries.async_setup(entry.entry_id)
    _, result = await options(hass, entry, abwasser_grippe_gelb=15)
    assert result["errors"] == {"base": "abwasser_gelb_ueber_rot"}


async def test_messstelle_waehlen_und_beim_ortswechsel_zuruecksetzen(hass, entry, fetch, fetch_wastewater):
    fetch_wastewater.side_effect = None
    fetch_wastewater.return_value = example_wastewater()
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    form = await hass.config_entries.options.async_init(entry.entry_id)
    choices = form["data_schema"].schema["abwasser"].schema.schema["messstelle"].config["options"]
    assert choices == ["auto", "keine", "Kiel", "Oldenburg"]
    await options(hass, entry, messstelle="Kiel")
    await hass.async_block_till_done(wait_background_tasks=True)
    assert fetch_wastewater.await_args.args[1:] == ("Oldenburg", "Kiel", None)
    await options(hass, entry, ort="11")
    assert entry.options["messstelle"] == "auto"
    await options(hass, entry, ort="03451", messstelle="Oldenburg")
    assert entry.options["messstelle"] == "Oldenburg"
