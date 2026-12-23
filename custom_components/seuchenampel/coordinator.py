"""Zweimal täglich abrufen, letzten Stand aufbewahren, Anstiege melden."""
from __future__ import annotations

import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.start import async_at_started
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from . import logic, survstat
from .const import DEFAULT_THRESHOLDS, DISEASES, DOMAIN, EVENT_LEVEL_RAISED, REGIONS, UPDATE_INTERVAL

_LOGGER = logging.getLogger(__name__)
_STORE_VERSION = 1

type SeuchenampelConfigEntry = ConfigEntry[SeuchenampelCoordinator]


def _sentence(rise: dict[str, Any]) -> str:
    number = f"{rise['inzidenz']:.1f}".replace(".", ",")
    return (
        f"{DISEASES[rise['krankheit']]} in {REGIONS[rise['region']]} "
        f"ist jetzt {rise['stufe']} ({number} je 100.000)."
    )


class SeuchenampelCoordinator(DataUpdateCoordinator[logic.Data]):
    config_entry: SeuchenampelConfigEntry

    def __init__(self, hass: HomeAssistant, entry: SeuchenampelConfigEntry) -> None:
        super().__init__(hass, _LOGGER, config_entry=entry, name=DOMAIN, update_interval=UPDATE_INTERVAL)
        self._store: Store[logic.Data] = Store(hass, _STORE_VERSION, DOMAIN)
        self._last: logic.Data | None = None
        self._offline = False

    @property
    def thresholds(self) -> dict[str, tuple[float, float]]:
        options = self.config_entry.options
        return {
            disease: (options.get(f"{disease}_gelb", yellow), options.get(f"{disease}_rot", red))
            for disease, (yellow, red) in DEFAULT_THRESHOLDS.items()
        }

    async def async_load(self) -> None:
        self._last = await self._store.async_load()

    async def async_forget(self) -> None:
        await self._store.async_remove()

    async def _async_update_data(self) -> logic.Data:
        today = dt_util.now().date()
        try:
            new = await survstat.fetch(async_get_clientsession(self.hass), logic.shown_week(today))
        except survstat.SurvStatError as exc:
            if self._last is None:
                raise UpdateFailed(str(exc)) from exc
            if not self._offline:
                _LOGGER.warning("Zeige weiter die letzten Werte: %s", exc)
            self._offline = True
            return self._last
        self._offline = False
        if rises := logic.rises(self._last, new, self.thresholds, today):
            self._announce(rises)
        self._last = new
        await self._store.async_save(new)
        return new

    def _announce(self, rises: list[dict[str, Any]]) -> None:
        """Ein Ereignis je Abruf; beim Hochfahren erst, wenn Automationen laufen."""

        @callback
        def fire(hass: HomeAssistant) -> None:
            hass.bus.async_fire(
                EVENT_LEVEL_RAISED, {"anstiege": rises, "text": "\n".join(map(_sentence, rises))}
            )

        async_at_started(self.hass, fire)
