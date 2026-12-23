"""Seuchenampel: RKI-Inzidenzen für Oldenburg und Deutschland."""
from __future__ import annotations

from pathlib import Path

from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.typing import ConfigType
from homeassistant.loader import async_get_integration

from .const import DOMAIN
from .coordinator import SeuchenampelConfigEntry, SeuchenampelCoordinator

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
PLATFORMS = [Platform.SENSOR]
CARD = "seuchenampel-card.js"


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Karte ausliefern und laden; läuft einmal je Start, auch bei mehrfachem Neuladen."""
    integration = await async_get_integration(hass, DOMAIN)
    path = Path(__file__).parent / "frontend" / CARD
    # Die Version in der Adresse sorgt dafür, dass Browser nach einem Update neu laden
    await hass.http.async_register_static_paths([StaticPathConfig(f"/{DOMAIN}/{CARD}", str(path), True)])
    add_extra_js_url(hass, f"/{DOMAIN}/{CARD}?v={integration.version}")
    return True


async def async_setup_entry(hass: HomeAssistant, entry: SeuchenampelConfigEntry) -> bool:
    coordinator = SeuchenampelCoordinator(hass, entry)
    await coordinator.async_load()
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: SeuchenampelConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(hass: HomeAssistant, entry: SeuchenampelConfigEntry) -> None:
    await SeuchenampelCoordinator(hass, entry).async_forget()
