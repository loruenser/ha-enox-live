"""Config flow for enox.live."""

from __future__ import annotations

import hashlib

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .api import (
    EnoxApiClient,
    EnoxApiError,
    EnoxAuthenticationError,
    EnoxConnectionError,
    EnoxInvalidResponse,
)
from .const import CONF_API_KEY, DOMAIN


def _valid_api_key(api_key: str) -> bool:
    """Reject empty, oversized, or control-character API keys before HTTP use."""
    return (
        0 < len(api_key) <= 512
        and api_key.isascii()
        and not any(ord(character) < 32 or ord(character) == 127 for character in api_key)
    )


class EnoxLiveConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle a config flow for enox.live."""

    VERSION = 1

    async def async_step_user(self, user_input: dict | None = None):
        """Ask for an API key and validate it against the readings API."""
        errors: dict[str, str] = {}
        if user_input is not None:
            api_key = user_input[CONF_API_KEY].strip()
            if not _valid_api_key(api_key):
                errors["base"] = "invalid_auth"
            else:
                client = EnoxApiClient(async_get_clientsession(self.hass), api_key)
                try:
                    await client.async_get_readings()
                    # HTTP 204 is a successful empty result: allow setup without a
                    # meter so the integration can be dry-tested before purchase.
                    # Do not expose the API key in the entry title or unique ID.
                    await self.async_set_unique_id(
                        hashlib.sha256(api_key.encode()).hexdigest()
                    )
                    self._abort_if_unique_id_configured()
                    return self.async_create_entry(
                        title="enox.live", data={CONF_API_KEY: api_key}
                    )
                except EnoxAuthenticationError:
                    errors["base"] = "invalid_auth"
                except EnoxConnectionError:
                    errors["base"] = "cannot_connect"
                except EnoxInvalidResponse:
                    errors["base"] = "invalid_response"
                except EnoxApiError:
                    errors["base"] = "cannot_connect"

        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {vol.Required(CONF_API_KEY): TextSelector(
                    TextSelectorConfig(type=TextSelectorType.PASSWORD)
                )}
            ),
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
            if not _valid_api_key(api_key):
                errors["base"] = "invalid_auth"
            else:
                try:
                    await EnoxApiClient(
                        async_get_clientsession(self.hass), api_key
                    ).async_get_readings()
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
            data_schema=vol.Schema(
                {vol.Required(CONF_API_KEY): TextSelector(
                    TextSelectorConfig(type=TextSelectorType.PASSWORD)
                )}
            ),
            errors=errors,
            description_placeholders={"name": entry.title},
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        """Return the options flow."""
        return EnoxLiveOptionsFlow()


class EnoxLiveOptionsFlow(config_entries.OptionsFlow):
    """Allow changing the polling interval."""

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
