"""Sensors exposed by enox.live."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

from homeassistant.components.sensor import SensorEntity, SensorEntityDescription, SensorStateClass
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    UnitOfElectricCurrent,
    UnitOfElectricPotential,
    UnitOfEnergy,
    UnitOfPower,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import EnoxDataUpdateCoordinator


@dataclass(frozen=True, kw_only=True)
class EnoxSensorDescription(SensorEntityDescription):
    """Describe a sensor and its normalized data field."""

    value_fn: Callable[[dict[str, Any]], int | float | str | None]
    suffix: str = ""


SENSORS: tuple[EnoxSensorDescription, ...] = (
    EnoxSensorDescription(
        key="power_import", name="Power import", icon="mdi:transmission-tower-import",
        native_unit_of_measurement=UnitOfPower.WATT, device_class="power",
        state_class=SensorStateClass.MEASUREMENT, value_fn=lambda data: data.get("power_import"),
    ),
    EnoxSensorDescription(
        key="power_export", name="Power export", icon="mdi:transmission-tower-export",
        native_unit_of_measurement=UnitOfPower.WATT, device_class="power",
        state_class=SensorStateClass.MEASUREMENT, value_fn=lambda data: data.get("power_export"),
    ),
    EnoxSensorDescription(
        key="energy_import", name="Energy imported", icon="mdi:lightning-bolt",
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR, device_class="energy",
        state_class=SensorStateClass.TOTAL_INCREASING,
        suggested_display_precision=3,
        value_fn=lambda data: _wh_to_kwh(data.get("energy_import_wh")),
    ),
    EnoxSensorDescription(
        key="energy_export", name="Energy exported", icon="mdi:solar-power",
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR, device_class="energy",
        state_class=SensorStateClass.TOTAL_INCREASING,
        suggested_display_precision=3,
        value_fn=lambda data: _wh_to_kwh(data.get("energy_export_wh")),
    ),
    *tuple(
        EnoxSensorDescription(
            key=f"voltage_l{phase}", name=f"Voltage L{phase}", icon="mdi:sine-wave",
            native_unit_of_measurement=UnitOfElectricPotential.VOLT,
            device_class="voltage", state_class=SensorStateClass.MEASUREMENT,
            value_fn=lambda data, field=f"voltage_l{phase}": data.get(field),
        )
        for phase in (1, 2, 3)
    ),
    *tuple(
        EnoxSensorDescription(
            key=f"current_l{phase}", name=f"Current L{phase}", icon="mdi:current-ac",
            native_unit_of_measurement=UnitOfElectricCurrent.AMPERE,
            device_class="current", state_class=SensorStateClass.MEASUREMENT,
            value_fn=lambda data, field=f"current_l{phase}": data.get(field),
        )
        for phase in (1, 2, 3)
    ),
    EnoxSensorDescription(
        key="wifi_strength", name="Wi-Fi signal strength", icon="mdi:wifi",
        native_unit_of_measurement="dBm", entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda data: data.get("wifi_strength"),
    ),
    EnoxSensorDescription(
        key="firmware", name="Firmware", icon="mdi:chip",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda data: data.get("firmware"),
    ),
)


def _wh_to_kwh(value: int | float | None) -> float | None:
    """Convert API Watt-hours into Home Assistant's kWh energy unit."""
    if value is None:
        return None
    return float(value) / 1000


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Create sensors for every enox.live device on the account."""
    coordinator: EnoxDataUpdateCoordinator = hass.data[DOMAIN][entry.entry_id]
    known_device_ids: set[str] = set()

    def add_new_device_sensors() -> None:
        """Add sensors when the API starts returning a device's first reading."""
        new_device_ids = set(coordinator.data) - known_device_ids
        if not new_device_ids:
            return
        async_add_entities(
            EnoxLiveSensor(coordinator, device_id, description)
            for device_id in sorted(new_device_ids)
            for description in SENSORS
        )
        known_device_ids.update(new_device_ids)

    entry.async_on_unload(coordinator.async_add_listener(add_new_device_sensors))
    add_new_device_sensors()


class EnoxLiveSensor(CoordinatorEntity[EnoxDataUpdateCoordinator], SensorEntity):
    """A sensor backed by one field in the current enox reading."""

    entity_description: EnoxSensorDescription
    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: EnoxDataUpdateCoordinator,
        device_id: str,
        description: EnoxSensorDescription,
    ) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        self._device_id = device_id
        self._attr_unique_id = f"{device_id}_{description.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, device_id)},
            name="enox.live",
            manufacturer="enox.energy / Salzburg AG",
            model="enox.live Stick",
            sw_version=coordinator.data[device_id].get("firmware"),
        )

    @property
    def native_value(self) -> int | float | str | None:
        """Return the latest sensor value."""
        data = self.coordinator.data.get(self._device_id, {})
        return self.entity_description.value_fn(data)

    @property
    def available(self) -> bool:
        """Unavailable if the API call failed or the meter disappeared."""
        return super().available and self._device_id in self.coordinator.data

    @property
    def extra_state_attributes(self) -> dict[str, str | None]:
        """Expose the source and observation timestamps for troubleshooting."""
        data = self.coordinator.data.get(self._device_id, {})
        return {
            "reading_from": data.get("reading_from"),
            "received_at": data.get("received_at"),
        }
