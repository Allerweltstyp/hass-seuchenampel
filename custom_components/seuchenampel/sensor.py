"""Je Krankheit und Region ein Sensor für die Inzidenz und einer für das Abwasser."""
from __future__ import annotations

from datetime import date
from typing import Any

from homeassistant.components.sensor import SensorEntity, SensorStateClass
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from . import logic, wastewater as ww
from .const import DISEASES, DOMAIN, PLACE, REGIONS, WASTEWATER
from .coordinator import SeuchenampelConfigEntry, SeuchenampelCoordinator, WastewaterCoordinator


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SeuchenampelConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    incidence, wastewater = entry.runtime_data.incidence, entry.runtime_data.wastewater
    _add(hass, entry, async_add_entities, False, [
        IncidenceSensor(incidence, region, disease) for region in REGIONS for disease in DISEASES
    ])

    # Welche Messstelle zum Ort gehört, steht erst nach dem ersten Abruf fest
    added = False

    @callback
    def add_wastewater() -> None:
        nonlocal added
        if added or wastewater.data is None:
            return
        added = True
        _add(hass, entry, async_add_entities, True, [
            WastewaterSensor(wastewater, region, disease)
            for region in REGIONS for disease in wastewater.data["values"][region]
        ])

    entry.async_on_unload(wastewater.async_add_listener(add_wastewater))
    add_wastewater()


def _add(
    hass: HomeAssistant,
    entry: SeuchenampelConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
    wastewater: bool,
    sensors: list[SensorEntity],
) -> None:
    """Sensoren einer Art anlegen und dabei die des alten Orts entfernen.

    Neue Sensoren statt umbenannter verhindern, dass sich im Verlauf die Zahlen
    zweier Orte mischen.
    """
    current = {sensor.unique_id for sensor in sensors}
    registry = er.async_get(hass)
    for known in er.async_entries_for_config_entry(registry, entry.entry_id):
        is_wastewater = known.unique_id.startswith(f"{DOMAIN}_{WASTEWATER}_")
        if is_wastewater == wastewater and known.unique_id not in current:
            registry.async_remove(known.entity_id)
    async_add_entities(sensors)


_DEVICE = DeviceInfo(
    identifiers={(DOMAIN, DOMAIN)},
    name="Seuchenampel",
    manufacturer="Robert Koch-Institut",
    model="SurvStat@RKI",
    entry_type=DeviceEntryType.SERVICE,
    configuration_url="https://survstat.rki.de/",
)


class IncidenceSensor(CoordinatorEntity[SeuchenampelCoordinator], SensorEntity):
    _attr_has_entity_name = True
    _attr_attribution = "Daten: Robert Koch-Institut, SurvStat@RKI"
    _attr_device_info = _DEVICE
    _attr_icon = "mdi:virus"
    _attr_native_unit_of_measurement = "je 100.000"
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_suggested_display_precision = 1

    def __init__(self, coordinator: SeuchenampelCoordinator, region: str, disease: str) -> None:
        super().__init__(coordinator)
        self._region = region
        self._disease = disease
        self._attr_name = f"{DISEASES[disease]} {coordinator.region_name(region)}"
        self._attr_unique_id = f"{DOMAIN}_{disease}_{coordinator.place if region == PLACE else region}"

    @property
    def _cell(self) -> dict[str, float]:
        return self.coordinator.data["values"][self._region][self._disease]

    @property
    def native_value(self) -> float:
        return round(self._cell["inzidenz"], 1)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        cell = self._cell
        week: logic.Week = tuple(self.coordinator.data["week"])
        stale = logic.is_stale(week, dt_util.now().date())
        limits = self.coordinator.thresholds[self._disease]
        return {
            "region": self._region,
            "ort": self.coordinator.region_name(self._region),
            "krankheit": self._disease,
            "stufe": logic.GREY if stale else logic.level(cell["inzidenz"], *limits),
            "trend": None if stale else logic.trend(
                week, cell["inzidenz"], cell["inzidenz_vorwoche"], cell["fallzahl"], cell["fallzahl_vorwoche"]
            ),
            "gelb_ab": limits[0],
            "rot_ab": limits[1],
            "fallzahl": cell["fallzahl"],
            "woche": f"{week[0]}-W{week[1]:02}",
            "woche_text": logic.week_label(week),
            "feiertage": logic.is_holiday_week(week),
            "veraltet": stale,
        }


class WastewaterSensor(CoordinatorEntity[WastewaterCoordinator], SensorEntity):
    _attr_has_entity_name = True
    _attr_attribution = "Daten: Robert Koch-Institut, Abwassersurveillance AMELAG, CC BY 4.0"
    _attr_device_info = _DEVICE
    _attr_icon = "mdi:waves"
    _attr_native_unit_of_measurement = "Tsd. Genkopien/l"
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_suggested_display_precision = 1

    def __init__(self, coordinator: WastewaterCoordinator, region: str, disease: str) -> None:
        super().__init__(coordinator)
        self._region = region
        self._disease = disease
        name = coordinator.region_name(region)
        self._attr_name = f"Abwasser {DISEASES[disease]} {name}"
        self._attr_unique_id = f"{DOMAIN}_{WASTEWATER}_{disease}_{name if region == PLACE else region}"

    @property
    def _cell(self) -> dict[str, Any]:
        return self.coordinator.data["values"][self._region][self._disease]

    @property
    def native_value(self) -> float:
        return round(self._cell["viruslast"], 1)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        cell = self._cell
        stale = ww.is_stale(cell, dt_util.now().date())
        until = date.fromisoformat(cell["bis"])
        limits = self.coordinator.thresholds[self._disease]
        return {
            "quelle": WASTEWATER,
            "region": self._region,
            "ort": self.coordinator.region_name(self._region),
            "krankheit": self._disease,
            "stufe": logic.GREY if stale else ww.level(cell, limits),
            "trend": None if stale else ww.trend(cell),
            "gelb_ab": limits[0],
            "rot_ab": limits[1],
            "unter_bestimmungsgrenze": cell["unter_grenze"],
            "bis": cell["bis"],
            "woche_text": f"Woche bis {until.day}.{until.month}.",
            "veraltet": stale,
        }
