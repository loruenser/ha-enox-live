"""Coordinator for enox.live cloud data."""

from __future__ import annotations

import logging
from datetime import timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import (
    EnoxApiClient,
    EnoxApiError,
    EnoxAuthenticationError,
    EnoxConnectionError,
    EnoxInvalidResponse,
)
from .const import DOMAIN, UPDATE_INTERVAL


def _reading_time(reading: dict[str, Any]) -> str:
    """Return the meter timestamp, falling back to the API receipt timestamp."""
    return str(reading.get("reading_from") or reading.get("received_at") or "")


def _latest_reading(readings: list[Any]) -> dict[str, Any] | None:
    """Select the newest reading if the service returns more than one."""
    valid = [item for item in readings if isinstance(item, dict)]
    if not valid:
        return None
    return max(valid, key=_reading_time)


def _normalize_device(device: dict[str, Any]) -> dict[str, Any] | None:
    """Normalize either documented API representation into one internal shape."""
    device_id = device.get("deviceId")
    reading = _latest_reading(device.get("readings", []))
    if not isinstance(device_id, str) or not device_id or reading is None:
        return None

    if "1-0:1.8.0" in reading or "1-0:1.7.0" in reading:
        values = {
            "power_import": reading.get("1-0:1.7.0"),
            "power_export": reading.get("1-0:2.7.0"),
            "energy_import_wh": reading.get("1-0:1.8.0"),
            "energy_export_wh": reading.get("1-0:2.8.0"),
            "voltage_l1": reading.get("1-0:32.7.0"),
            "voltage_l2": reading.get("1-0:52.7.0"),
            "voltage_l3": reading.get("1-0:72.7.0"),
            "current_l1": reading.get("1-0:31.7.0"),
            "current_l2": reading.get("1-0:51.7.0"),
            "current_l3": reading.get("1-0:71.7.0"),
        }
    else:
        power = reading.get("power") or {}
        energy = reading.get("energy") or {}
        voltage = reading.get("voltage") or {}
        current = reading.get("current") or {}
        values = {
            "power_import": power.get("draw"),
            "power_export": power.get("feed"),
            "energy_import_wh": energy.get("consumption"),
            # The API's human-readable schema labels this field inconsistently;
            # normalize to Wh, as used by OBIS 1-0:2.8.0 and the API examples.
            "energy_export_wh": energy.get("feedIn"),
            "voltage_l1": voltage.get("L1"),
            "voltage_l2": voltage.get("L2"),
            "voltage_l3": voltage.get("L3"),
            "current_l1": current.get("L1"),
            "current_l2": current.get("L2"),
            "current_l3": current.get("L3"),
        }

    info = device.get("deviceInformation") or {}
    return {
        "device_id": device_id,
        "reading_from": reading.get("reading_from"),
        "received_at": reading.get("received_at"),
        "firmware": info.get("firmware"),
        "wifi_strength": info.get("wifiStrength"),
        **values,
    }


class EnoxDataUpdateCoordinator(DataUpdateCoordinator[dict[str, dict[str, Any]]]):
    """Fetch readings and expose one normalized record per enox device."""

    config_entry: ConfigEntry

    def __init__(
        self, hass: HomeAssistant, entry: ConfigEntry, client: EnoxApiClient
    ) -> None:
        self.client = client
        super().__init__(
            hass,
            logger=logging.getLogger(__name__),
            name=DOMAIN,
            update_interval=timedelta(
                seconds=entry.options.get("scan_interval", UPDATE_INTERVAL.total_seconds())
            ),
            config_entry=entry,
        )

    async def _async_update_data(self) -> dict[str, dict[str, Any]]:
        """Fetch all accessible device readings."""
        try:
            response = await self.client.async_get_readings()
        except EnoxAuthenticationError as err:
            raise ConfigEntryAuthFailed from err
        except (EnoxConnectionError, EnoxApiError) as err:
            raise UpdateFailed(str(err)) from err
        devices = {
            normalized["device_id"]: normalized
            for item in response["devices"]
            if isinstance(item, dict)
            if (normalized := _normalize_device(item)) is not None
        }
        if not devices:
            raise UpdateFailed("No meter readings are available for this API key")
        return devices
