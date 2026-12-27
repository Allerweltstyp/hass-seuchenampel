"""Seuchenampel: RKI-Inzidenzen für einen Ort und Deutschland."""
from __future__ import annotations

import logging
import shutil
from pathlib import Path

from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import config_validation as cv, entity_registry as er
from homeassistant.helpers.typing import ConfigType
from homeassistant.loader import async_get_integration

from .const import CONF_PLACE, DOMAIN
from .coordinator import (
    OLDENBURG,
    SeuchenampelConfigEntry,
    SeuchenampelCoordinator,
    SeuchenampelData,
    WastewaterCoordinator,
)

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
PLATFORMS = [Platform.SENSOR]
CARD = "seuchenampel-card.js"
BLUEPRINT = "farbe_gestiegen.yaml"
_LOGGER = logging.getLogger(__name__)


def _install_blueprint(target: Path) -> None:
    """Automationsvorlage ablegen, eine vorhandene Fassung aber nie überschreiben."""
    if target.exists():
        return
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(Path(__file__).parent / "blueprints" / BLUEPRINT, target)
    except OSError as exc:
        _LOGGER.warning("Automationsvorlage konnte nicht abgelegt werden: %s", exc)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Karte und Automationsvorlage bereitstellen; läuft nur einmal je Start."""
    integration = await async_get_integration(hass, DOMAIN)
    path = Path(__file__).parent / "frontend" / CARD
    # Die Version in der Adresse sorgt dafür, dass Browser nach einem Update neu laden
    await hass.http.async_register_static_paths([StaticPathConfig(f"/{DOMAIN}/{CARD}", str(path), True)])
    add_extra_js_url(hass, f"/{DOMAIN}/{CARD}?v={integration.version}")
    target = Path(hass.config.path("blueprints", "automation", DOMAIN, BLUEPRINT))
    await hass.async_add_executor_job(_install_blueprint, target)
    return True


async def async_migrate_entry(hass: HomeAssistant, entry: SeuchenampelConfigEntry) -> bool:
    """Version 1.0 kannte nur Oldenburg; Sensoren und Verlauf bleiben erhalten."""
    if entry.version == 1 and entry.minor_version < 2:

        @callback
        def new_unique_id(sensor: er.RegistryEntry) -> dict[str, str] | None:
            base, _, place = sensor.unique_id.rpartition("_")
            return {"new_unique_id": f"{base}_{OLDENBURG}"} if place == "oldenburg" else None

        await er.async_migrate_entries(hass, entry.entry_id, new_unique_id)
        hass.config_entries.async_update_entry(
            entry, options={CONF_PLACE: OLDENBURG, **entry.options}, minor_version=2
        )
    return True


async def async_setup_entry(hass: HomeAssistant, entry: SeuchenampelConfigEntry) -> bool:
    coordinator = SeuchenampelCoordinator(hass, entry)
    await coordinator.async_load()
    await coordinator.async_config_entry_first_refresh()
    wastewater = WastewaterCoordinator(hass, entry)
    await wastewater.async_load()
    entry.runtime_data = SeuchenampelData(coordinator, wastewater)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    # Der erste Abruf lädt eine große Datei und soll den Start nicht aufhalten
    entry.async_create_background_task(hass, wastewater.async_refresh(), f"{DOMAIN} Abwasser")
    return True


async def async_unload_entry(hass: HomeAssistant, entry: SeuchenampelConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(hass: HomeAssistant, entry: SeuchenampelConfigEntry) -> None:
    await SeuchenampelCoordinator(hass, entry).async_forget()
    await WastewaterCoordinator(hass, entry).async_forget()
