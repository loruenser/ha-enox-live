"""Small asynchronous client for the enox.live Readings API."""

from __future__ import annotations

import asyncio
from typing import Any

from aiohttp import ClientError, ClientSession

from .const import API_URL


class EnoxApiError(Exception):
    """Base exception for API failures."""


class EnoxAuthenticationError(EnoxApiError):
    """The API key is invalid or lacks permission."""


class EnoxConnectionError(EnoxApiError):
    """The API could not be reached."""


class EnoxInvalidResponse(EnoxApiError):
    """The API response did not contain usable readings."""


class EnoxApiClient:
    """Client for enox.live's cloud readings endpoint."""

    def __init__(self, session: ClientSession, api_key: str) -> None:
        self._session = session
        self._api_key = api_key

    async def async_get_readings(self) -> dict[str, Any]:
        """Fetch latest readings for every device accessible to the key."""
        try:
            async with asyncio.timeout(15):
                async with self._session.get(
                    API_URL,
                    headers={"x-api-key": self._api_key, "Accept": "application/json+obis"},
                ) as response:
                    if response.status in (401, 403):
                        raise EnoxAuthenticationError("API key is invalid or lacks read access")
                    if response.status == 429:
                        raise EnoxApiError("enox.live API rate limit reached")
                    if response.status >= 500:
                        raise EnoxConnectionError(f"enox.live returned HTTP {response.status}")
                    if response.status >= 400:
                        raise EnoxApiError(f"enox.live returned HTTP {response.status}")
                    payload = await response.json(content_type=None)
        except EnoxApiError:
            raise
        except (ClientError, TimeoutError) as err:
            raise EnoxConnectionError("Could not connect to enox.live") from err
        except (ValueError, TypeError) as err:
            raise EnoxInvalidResponse("enox.live returned invalid JSON") from err

        if not isinstance(payload, dict) or not isinstance(payload.get("devices"), list):
            raise EnoxInvalidResponse("Response is missing the devices list")
        return payload
