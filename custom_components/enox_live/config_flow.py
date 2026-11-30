"""Config flow for enox.live."""

from __future__ import annotations

import hashlib

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import (
    EnoxApiClient,
    EnoxApiError,
    EnoxAuthenticationError,
    EnoxConnectionError,
    EnoxInvalidResponse,
    EnoxNoReadings,
)
from .const import CONF_API_KEY, DOMAIN


class EnoxLiveConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle a config flow for enox.live."""

    VERSION = 1

    async def async_step_user(self, user_input: dict | None = None):
        """Ask for an API key and validate it against the readings API."""
        errors: dict[str, str] = {}
        if user_input is not None:
            api_key = user_input[CONF_API_KEY].strip()
            client = EnoxApiClient(async_get_clientsession(self.hass), api_key)
            try:
                response = await client.async_get_readings()
                devices = response.get("devices", [])
                if not any(
                    isinstance(device, dict)
                    and device.get("deviceId")
                    and device.get("readings")
                    for device in devices
                ):
                    errors["base"] = "no_readings"
                else:
                    # Do not expose the API key in the entry title or unique ID.
                    await self.async_set_unique_id(hashlib.sha256(api_key.encode()).hexdigest())
                    self._abort_if_unique_id_configured()
                    return self.async_create_entry(
                        title="enox.live", data={CONF_API_KEY: api_key}
                    )
            except EnoxAuthenticationError:
                errors["base"] = "invalid_auth"
            except EnoxConnectionError:
                errors["base"] = "cannot_connect"
            except EnoxNoReadings:
                errors["base"] = "no_readings"
            except EnoxInvalidResponse:
                errors["base"] = "invalid_response"
            except EnoxApiError:
                errors["base"] = "cannot_connect"

        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema({vol.Required(CONF_API_KEY): str}),
            errors=errors,
        )

    async def async_step_reauth(self, entry_data: dict):
        """Begin reauthentication when the API key is rejected."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input: dict | None = None):
        """Accept a replacement API key."""
        entry = self._get_reauth_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            api_key = user_input[CONF_API_KEY].strip()
            try:
                await EnoxApiClient(async_get_clientsession(self.hass), api_key).async_get_readings()
                return self.async_update_reload_and_abort(
                    entry,
                    data_updates={CONF_API_KEY: api_key},
                )
            except EnoxAuthenticationError:
                errors["base"] = "invalid_auth"
            except (EnoxConnectionError, EnoxApiError):
                errors["base"] = "cannot_connect"
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema({vol.Required(CONF_API_KEY): str}),
            errors=errors,
            description_placeholders={"name": entry.title},
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        """Return the options flow."""
        return EnoxLiveOptionsFlow(config_entry)


class EnoxLiveOptionsFlow(config_entries.OptionsFlow):
    """Allow changing the polling interval."""

    def __init__(self, config_entry):
        self.config_entry = config_entry

    async def async_step_init(self, user_input: dict | None = None):
        """Configure refresh interval in seconds."""
        if user_input is not None:
            return self.async_create_entry(title="", data=user_input)
        current = self.config_entry.options.get("scan_interval", 30)
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {vol.Required("scan_interval", default=current): vol.All(int, vol.Range(min=15, max=300))}
            ),
        )
