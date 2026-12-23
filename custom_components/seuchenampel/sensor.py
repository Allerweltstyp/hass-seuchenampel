"""Acht Sensoren: je Krankheit und Region die Inzidenz."""
from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import SensorEntity, SensorStateClass
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from . import logic
from .const import DISEASES, DOMAIN, PLACE, REGIONS
from .coordinator import SeuchenampelConfigEntry, SeuchenampelCoordinator


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SeuchenampelConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    sensors = [IncidenceSensor(entry.runtime_data, region, disease) for region in REGIONS for disease in DISEASES]
    # Nach einem Ortswechsel die Sensoren des alten Orts entfernen. Neue Sensoren statt
    # umbenannter verhindern, dass sich im Verlauf die Zahlen zweier Orte mischen.
    current = {sensor.unique_id for sensor in sensors}
    registry = er.async_get(hass)
    for known in er.async_entries_for_config_entry(registry, entry.entry_id):
        if known.unique_id not in current:
            registry.async_remove(known.entity_id)
    async_add_entities(sensors)


class IncidenceSensor(CoordinatorEntity[SeuchenampelCoordinator], SensorEntity):
    _attr_has_entity_name = True
    _attr_attribution = "Daten: Robert Koch-Institut, SurvStat@RKI"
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
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, DOMAIN)},
            name="Seuchenampel",
            manufacturer="Robert Koch-Institut",
            model="SurvStat@RKI",
            entry_type=DeviceEntryType.SERVICE,
            configuration_url="https://survstat.rki.de/",
        )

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
            "fallzahl": cell["fallzahl"],
            "woche": f"{week[0]}-W{week[1]:02}",
            "woche_text": logic.week_label(week),
            "feiertage": logic.is_holiday_week(week),
            "veraltet": stale,
        }
