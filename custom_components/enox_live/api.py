"""Small asynchronous client for the enox.live Readings API."""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any

from aiohttp import ClientError, ClientSession

from .const import API_URL

_LOGGER = logging.getLogger(__name__)
MAX_RESPONSE_BYTES = 1024 * 1024


def _reject_json_constant(value: str) -> None:
    """Reject non-standard JSON values such as NaN and Infinity."""
    raise ValueError(f"Invalid JSON constant: {value}")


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
                    allow_redirects=False,
                    ssl=True,
                ) as response:
                    if 300 <= response.status < 400:
                        raise EnoxConnectionError(
                            f"enox.live returned unexpected HTTP redirect {response.status}"
                        )
                    if response.status in (401, 403):
                        raise EnoxAuthenticationError("API key is invalid or lacks read access")
                    if response.status == 204:
                        _LOGGER.debug("enox.live has no readings yet (HTTP 204)")
                        return {"devices": []}
                    if response.status == 429:
                        raise EnoxApiError("enox.live API rate limit reached")
                    if response.status >= 500:
                        raise EnoxConnectionError(f"enox.live returned HTTP {response.status}")
                    if response.status >= 400:
                        raise EnoxApiError(f"enox.live returned HTTP {response.status}")
                    content_type = response.headers.get("Content-Type", "unknown")
                    if (
                        response.content_length is not None
                        and response.content_length > MAX_RESPONSE_BYTES
                    ):
                        raise EnoxInvalidResponse("enox.live response exceeds the 1 MiB limit")
                    try:
                        body = await response.content.readexactly(MAX_RESPONSE_BYTES + 1)
                    except asyncio.IncompleteReadError as err:
                        body = err.partial
                    if len(body) > MAX_RESPONSE_BYTES:
                        raise EnoxInvalidResponse("enox.live response exceeds the 1 MiB limit")
                    try:
                        payload = json.loads(body, parse_constant=_reject_json_constant)
                    except (json.JSONDecodeError, TypeError, ValueError, RecursionError) as err:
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
            root_keys = (
                sorted(
                    str(key).replace("\n", " ").replace("\r", " ")[:64]
                    for key in payload
                )[:32]
                if isinstance(payload, dict)
                else []
            )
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
