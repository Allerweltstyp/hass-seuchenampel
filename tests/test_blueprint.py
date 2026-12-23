"""Mitgelieferte Automationsvorlage: Ablage und Nachricht."""
from unittest.mock import patch

import pytest
from homeassistant.helpers import device_registry as dr
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_mock_service

TARGET = "blueprints/automation/seuchenampel/farbe_gestiegen.yaml"


@pytest.fixture
def config_dir(hass, tmp_path):
    hass.config.config_dir = str(tmp_path)
    return tmp_path


async def setup(hass, entry):
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


async def test_vorlage_wird_abgelegt(hass, entry, fetch, config_dir):
    await setup(hass, entry)
    assert "Seuchenampel" in (config_dir / TARGET).read_text()


async def test_eigene_aenderungen_bleiben(hass, entry, fetch, config_dir):
    (config_dir / TARGET).parent.mkdir(parents=True)
    (config_dir / TARGET).write_text("eigene Fassung")
    await setup(hass, entry)
    assert (config_dir / TARGET).read_text() == "eigene Fassung"


async def test_nicht_beschreibbarer_ordner_stoert_nicht(hass, entry, fetch, config_dir):
    (config_dir / "blueprints").write_text("Datei statt Ordner")
    await setup(hass, entry)
    assert hass.states.get("sensor.seuchenampel_grippe_deutschland")


async def test_nachricht_aufs_handy(hass, entry, fetch, config_dir):
    await setup(hass, entry)
    phone = MockConfigEntry(domain="mobile_app", data={})
    phone.add_to_hass(hass)
    device = dr.async_get(hass).async_get_or_create(
        config_entry_id=phone.entry_id, identifiers={("mobile_app", "handy")}, name="Handy")
    calls = async_mock_service(hass, "notify", "mobile_app_handy")
    module = "homeassistant.components.mobile_app.device_action"
    with patch(f"{module}.webhook_id_from_device_id", return_value="x"), \
         patch(f"{module}.get_notify_service", return_value="mobile_app_handy"):
        assert await async_setup_component(hass, "automation", {"automation": {
            "use_blueprint": {"path": "seuchenampel/farbe_gestiegen.yaml", "input": {"handy": device.id}}}})
        await hass.async_block_till_done()
        text = "Grippe in Oldenburg ist jetzt gelb (6,2 je 100.000)."
        hass.bus.async_fire("seuchenampel_farbe_gestiegen", {"text": text, "anstiege": []})
        await hass.async_block_till_done()
    assert len(calls) == 1
    assert calls[0].data["message"] == text
    assert calls[0].data["title"] == "Seuchenampel"
