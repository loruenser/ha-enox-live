"""Coordinator for enox.live cloud data."""

from __future__ import annotations

import logging
import math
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
    value = reading.get("reading_from") or reading.get("received_at") or ""
    return value[:64] if isinstance(value, str) else ""


def _latest_reading(readings: Any) -> dict[str, Any] | None:
    """Select the newest reading if the service returns more than one."""
    if not isinstance(readings, list):
        return None
    valid = [item for item in readings if isinstance(item, dict)]
    if not valid:
        return None
    return max(valid, key=_reading_time)


def _number(value: Any) -> int | float | None:
    """Accept only finite JSON numbers for Home Assistant numeric sensors."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if isinstance(value, int):
        return value if value.bit_length() <= 1023 else None
    return value if math.isfinite(value) else None


def _short_text(value: Any, limit: int = 128) -> str | None:
    """Bound and sanitize optional text coming from the remote API."""
    if not isinstance(value, str):
        return None
    return "".join(char for char in value if char.isprintable())[:limit] or None


def _normalize_device(device: dict[str, Any]) -> dict[str, Any] | None:
    """Normalize either documented API representation into one internal shape."""
    device_id = device.get("deviceId")
    reading = _latest_reading(device.get("readings", []))
    if (
        not isinstance(device_id, str)
        or not device_id.strip()
        or len(device_id) > 128
        or any(ord(char) < 32 or ord(char) == 127 for char in device_id)
        or reading is None
    ):
        return None

    if "1-0:1.8.0" in reading or "1-0:1.7.0" in reading:
        values = {
            "power_import": _number(reading.get("1-0:1.7.0")),
            "power_export": _number(reading.get("1-0:2.7.0")),
            "energy_import_wh": _number(reading.get("1-0:1.8.0")),
            "energy_export_wh": _number(reading.get("1-0:2.8.0")),
            "voltage_l1": _number(reading.get("1-0:32.7.0")),
            "voltage_l2": _number(reading.get("1-0:52.7.0")),
            "voltage_l3": _number(reading.get("1-0:72.7.0")),
            "current_l1": _number(reading.get("1-0:31.7.0")),
            "current_l2": _number(reading.get("1-0:51.7.0")),
            "current_l3": _number(reading.get("1-0:71.7.0")),
        }
    else:
        power = reading.get("power")
        energy = reading.get("energy")
        voltage = reading.get("voltage")
        current = reading.get("current")
        power = power if isinstance(power, dict) else {}
        energy = energy if isinstance(energy, dict) else {}
        voltage = voltage if isinstance(voltage, dict) else {}
        current = current if isinstance(current, dict) else {}
        values = {
            "power_import": _number(power.get("draw")),
            "power_export": _number(power.get("feed")),
            "energy_import_wh": _number(energy.get("consumption")),
            # The API's human-readable schema labels this field inconsistently;
            # normalize to Wh, as used by OBIS 1-0:2.8.0 and the API examples.
            "energy_export_wh": _number(energy.get("feedIn")),
            "voltage_l1": _number(voltage.get("L1")),
            "voltage_l2": _number(voltage.get("L2")),
            "voltage_l3": _number(voltage.get("L3")),
            "current_l1": _number(current.get("L1")),
            "current_l2": _number(current.get("L2")),
            "current_l3": _number(current.get("L3")),
        }

    info = device.get("deviceInformation")
    info = info if isinstance(info, dict) else {}
    return {
        "device_id": device_id,
        "reading_from": _short_text(reading.get("reading_from"), 64),
        "received_at": _short_text(reading.get("received_at"), 64),
        "firmware": _short_text(info.get("firmware")),
        "wifi_strength": _number(info.get("wifiStrength")),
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
        return devices
