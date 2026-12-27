"""Zweimal täglich abrufen, letzten Stand aufbewahren, Anstiege melden."""
from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.start import async_at_started
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from . import logic, survstat, wastewater
from .const import (
    CONF_PLACE,
    CONF_SITE,
    DEFAULT_THRESHOLDS,
    DEFAULT_WASTEWATER_THRESHOLDS,
    DISEASES,
    DOMAIN,
    EVENT_LEVEL_RAISED,
    GERMANY,
    PLACE,
    SITE_AUTO,
    UPDATE_INTERVAL,
    WASTEWATER,
)
from .places import PLACES

_LOGGER = logging.getLogger(__name__)
_STORE_VERSION = 2
OLDENBURG = "03403"  # in Version 1.0 der einzige Ort

type SeuchenampelConfigEntry = ConfigEntry[SeuchenampelData]


@dataclass
class SeuchenampelData:
    """Meldezahlen und Abwasserwerte werden unabhängig voneinander abgerufen."""

    incidence: SeuchenampelCoordinator
    wastewater: WastewaterCoordinator


def _sentence(rise: dict[str, Any]) -> str:
    name = f"{rise['ort']}: {DISEASES[rise['krankheit']]}"
    if rise.get("quelle") == WASTEWATER:
        number = f"{rise['viruslast']:.1f}".replace(".", ",")
        return f"{name} im Abwasser ist jetzt {rise['stufe']} ({number} Tsd. Genkopien je Liter)."
    number = f"{rise['inzidenz']:.1f}".replace(".", ",")
    return f"{name} ist jetzt {rise['stufe']} ({number} je 100.000)."


def _announce(hass: HomeAssistant, rises: list[dict[str, Any]]) -> None:
    """Ein Ereignis je Abruf; beim Hochfahren erst, wenn Automationen laufen."""

    @callback
    def fire(hass: HomeAssistant) -> None:
        hass.bus.async_fire(EVENT_LEVEL_RAISED, {"anstiege": rises, "text": "\n".join(map(_sentence, rises))})

    async_at_started(hass, fire)


class _DataStore(Store[logic.Data]):
    async def _async_migrate_func(
        self, old_major_version: int, old_minor_version: int, old_data: dict[str, Any]
    ) -> logic.Data:
        """Version 1 kannte nur Oldenburg."""
        values = dict(old_data["values"])
        values[PLACE] = values.pop("oldenburg")
        return {**old_data, "ort": OLDENBURG, "values": values}


class SeuchenampelCoordinator(DataUpdateCoordinator[logic.Data]):
    config_entry: SeuchenampelConfigEntry

    def __init__(self, hass: HomeAssistant, entry: SeuchenampelConfigEntry) -> None:
        super().__init__(hass, _LOGGER, config_entry=entry, name=DOMAIN, update_interval=UPDATE_INTERVAL)
        self._store = _DataStore(hass, _STORE_VERSION, DOMAIN)
        self._last: logic.Data | None = None
        self._offline = False

    @property
    def place(self) -> str:
        """Schlüssel des gewählten Orts."""
        return self.config_entry.options[CONF_PLACE]

    def region_name(self, region: str) -> str:
        return PLACES[self.place][0] if region == PLACE else "Deutschland"

    @property
    def thresholds(self) -> dict[str, tuple[float, float]]:
        options = self.config_entry.options
        return {
            disease: (options.get(f"{disease}_gelb", yellow), options.get(f"{disease}_rot", red))
            for disease, (yellow, red) in DEFAULT_THRESHOLDS.items()
        }

    async def async_load(self) -> None:
        stored = await self._store.async_load()
        # Zahlen eines früher gewählten Orts nicht weiterverwenden
        self._last = stored if stored and stored["ort"] == self.place else None

    async def async_forget(self) -> None:
        await self._store.async_remove()

    async def _async_update_data(self) -> logic.Data:
        today = dt_util.now().date()
        try:
            new = await survstat.fetch(async_get_clientsession(self.hass), self.place, logic.shown_week(today))
        except survstat.SurvStatError as exc:
            if self._last is None:
                raise UpdateFailed(str(exc)) from exc
            if not self._offline:
                _LOGGER.warning("Zeige weiter die letzten Werte: %s", exc)
            self._offline = True
            return self._last
        self._offline = False
        if rises := logic.rises(self._last, new, self.thresholds, today):
            _announce(self.hass, [{**rise, "ort": self.region_name(rise["region"])} for rise in rises])
        self._last = new
        await self._store.async_save(new)
        return new


class WastewaterCoordinator(DataUpdateCoordinator[logic.Data | None]):
    """Abwasserwerte; ihr Ausfall lässt die Meldezahlen unberührt."""

    config_entry: SeuchenampelConfigEntry

    def __init__(self, hass: HomeAssistant, entry: SeuchenampelConfigEntry) -> None:
        super().__init__(
            hass, _LOGGER, config_entry=entry, name=f"{DOMAIN} Abwasser", update_interval=UPDATE_INTERVAL
        )
        self._store: Store[logic.Data] = Store(hass, 1, f"{DOMAIN}.{WASTEWATER}")
        self._offline = False

    @property
    def _selection(self) -> list[str]:
        options = self.config_entry.options
        return [options[CONF_PLACE], options.get(CONF_SITE, SITE_AUTO)]

    def region_name(self, region: str) -> str:
        return self.data["standort"] if region == PLACE else "Deutschland"

    @property
    def thresholds(self) -> dict[str, tuple[float, float]]:
        options = self.config_entry.options
        return {
            disease: (
                options.get(f"{WASTEWATER}_{disease}_gelb", yellow),
                options.get(f"{WASTEWATER}_{disease}_rot", red),
            )
            for disease, (yellow, red) in DEFAULT_WASTEWATER_THRESHOLDS.items()
        }

    async def async_load(self) -> None:
        stored = await self._store.async_load()
        # Werte einer früher gewählten Messstelle nicht weiterverwenden
        if stored and stored["auswahl"] == self._selection:
            self.data = stored

    async def async_forget(self) -> None:
        await self._store.async_remove()

    async def _async_update_data(self) -> logic.Data:
        old = self.data
        place, choice = self._selection
        try:
            new = await wastewater.fetch(async_get_clientsession(self.hass), PLACES[place][0], choice, old)
        except wastewater.WastewaterError as exc:
            if old is None:
                raise UpdateFailed(str(exc)) from exc
            if not self._offline:
                _LOGGER.warning("Zeige weiter die letzten Abwasserwerte: %s", exc)
            self._offline = True
            return old
        self._offline = False
        new = {**new, "auswahl": self._selection}
        if new != old:
            if rises := wastewater.rises(old, new, self.thresholds, dt_util.now().date()):
                names = {PLACE: new["standort"], GERMANY: "Deutschland"}
                _announce(self.hass, [{**rise, "ort": names[rise["region"]]} for rise in rises])
            await self._store.async_save(new)
        return new
