"""Small asynchronous client for the enox.live Readings API."""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any

from aiohttp import ClientError, ClientSession

from .const import API_URL

_LOGGER = logging.getLogger(__name__)


class EnoxApiError(Exception):
    """Base exception for API failures."""


class EnoxAuthenticationError(EnoxApiError):
    """The API key is invalid or lacks permission."""


class EnoxConnectionError(EnoxApiError):
    """The API could not be reached."""


class EnoxInvalidResponse(EnoxApiError):
    """The API response did not contain usable readings."""


class EnoxNoReadings(EnoxApiError):
    """The API returned HTTP 204 with no readings in the response."""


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
                    if response.status == 204:
                        raise EnoxNoReadings("enox.live returned HTTP 204 (no response body)")
                    if response.status == 429:
                        raise EnoxApiError("enox.live API rate limit reached")
                    if response.status >= 500:
                        raise EnoxConnectionError(f"enox.live returned HTTP {response.status}")
                    if response.status >= 400:
                        raise EnoxApiError(f"enox.live returned HTTP {response.status}")
                    content_type = response.headers.get("Content-Type", "unknown")
                    body = await response.text()
                    try:
                        payload = json.loads(body)
                    except (json.JSONDecodeError, TypeError) as err:
                        _LOGGER.warning(
                            "enox.live returned a non-JSON response (HTTP %s, Content-Type %s)",
                            response.status,
                            content_type,
                        )
                        raise EnoxInvalidResponse(
                            f"Expected JSON, received Content-Type {content_type}"
                        ) from err
        except EnoxApiError:
            raise
        except (ClientError, TimeoutError) as err:
            raise EnoxConnectionError("Could not connect to enox.live") from err
        except (ValueError, TypeError) as err:
            raise EnoxInvalidResponse("enox.live returned invalid JSON") from err

        if not isinstance(payload, dict) or not isinstance(payload.get("devices"), list):
            root_type = type(payload).__name__
            root_keys = sorted(str(key) for key in payload) if isinstance(payload, dict) else []
            _LOGGER.warning(
                "Unexpected enox.live response structure (root type %s, keys %s); "
                "response contents omitted",
                root_type,
                root_keys,
            )
            raise EnoxInvalidResponse(
                f"Expected a JSON object with a devices list; got {root_type}"
            )
        return payload
