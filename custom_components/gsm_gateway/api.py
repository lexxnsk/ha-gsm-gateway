"""Small async client for the GSM Telegram Gateway REST API."""

from __future__ import annotations

from collections.abc import AsyncIterator
from dataclasses import dataclass
import json
from typing import Any

import aiohttp

from .const import SLOW_REQUEST_TIMEOUT


class GatewayError(Exception):
    """The gateway answered with an error."""


class AuthError(GatewayError):
    """The token is missing or wrong (HTTP 401)."""


class PermissionDenied(GatewayError):
    """The token lacks the right for this call, or the gateway forbids it (HTTP 403)."""


class CannotConnect(GatewayError):
    """The gateway cannot be reached."""


@dataclass(frozen=True)
class SseEvent:
    """One Server-Sent Event. `type` is `open` for the connection itself."""

    id: int | None
    type: str
    data: dict[str, Any]


class GatewayApi:
    """REST and SSE calls with a Bearer token."""

    def __init__(self, session: aiohttp.ClientSession, url: str, token: str) -> None:
        self._session = session
        self._url = url.rstrip("/")
        self._headers = {"Authorization": f"Bearer {token}"}

    @property
    def base_url(self) -> str:
        """Address of the gateway, without a trailing slash."""
        return self._url

    async def _raise_for_status(self, resp: aiohttp.ClientResponse) -> None:
        if resp.status < 400:
            return
        try:
            body = await resp.json(content_type=None)
            detail = body.get("detail") if isinstance(body, dict) else None
        except (aiohttp.ClientError, ValueError):
            detail = None
        message = f"HTTP {resp.status}: {detail}" if detail else f"HTTP {resp.status}"
        if resp.status == 401:
            raise AuthError(message)
        if resp.status == 403:
            raise PermissionDenied(message)
        raise GatewayError(message)

    async def _request(
        self,
        method: str,
        path: str,
        *,
        body: dict[str, Any] | None = None,
        timeout: float = 15,
    ) -> Any:  # noqa: ANN401
        try:
            async with self._session.request(
                method,
                f"{self._url}{path}",
                json=body,
                headers=self._headers,
                timeout=aiohttp.ClientTimeout(total=timeout),
            ) as resp:
                await self._raise_for_status(resp)
                if resp.status == 204:
                    return None
                return await resp.json(content_type=None)
        except (aiohttp.ClientError, TimeoutError) as err:
            raise CannotConnect(str(err) or type(err).__name__) from err

    async def health(self) -> dict[str, Any]:
        """Gateway lifecycle and last modem status (`status` right)."""
        return await self._request("GET", "/v1/health")

    async def stats(self) -> dict[str, Any]:
        """Counters of sent SMS: today, this billing month, this year, in total (`status` right; gateway 0.3 and later)."""
        return await self._request("GET", "/v1/stats")

    async def modem(self) -> dict[str, Any]:
        """Modem, SIM, network and signal (`status` right)."""
        return await self._request("GET", "/v1/modem")

    async def event_cursor(self) -> int:
        """Current tail of the event journal (`read` right)."""
        return int((await self._request("GET", "/v1/events/cursor"))["id"])

    async def send_sms(self, recipient: str, text: str) -> dict[str, Any]:
        """Send an SMS; returns when the modem has sent it or failed (`send` right)."""
        return await self._request(
            "POST",
            "/v1/messages",
            body={"recipient": recipient, "text": text},
            timeout=SLOW_REQUEST_TIMEOUT,
        )

    async def ussd(self, code: str) -> dict[str, Any]:
        """Send a USSD code (`ussd` right)."""
        return await self._request("POST", "/v1/ussd", body={"code": code}, timeout=SLOW_REQUEST_TIMEOUT)

    async def ussd_reply(self, text: str) -> dict[str, Any]:
        """Answer inside an open USSD session (`ussd` right)."""
        return await self._request("POST", "/v1/ussd/reply", body={"text": text}, timeout=SLOW_REQUEST_TIMEOUT)

    async def ussd_cancel(self) -> None:
        """Close the USSD session (`ussd` right)."""
        await self._request("DELETE", "/v1/ussd")

    async def stream_events(self, last_id: int | None) -> AsyncIterator[SseEvent]:
        """Yield an `open` event, then every journal event after `last_id`, until the stream ends."""
        headers = {**self._headers, "Accept": "text/event-stream"}
        if last_id is not None:
            headers["Last-Event-ID"] = str(last_id)
        # The gateway pings every 15 s: a silent minute means a dead connection.
        timeout = aiohttp.ClientTimeout(total=None, connect=15, sock_read=60)
        try:
            async with self._session.get(f"{self._url}/v1/events", headers=headers, timeout=timeout) as resp:
                await self._raise_for_status(resp)
                yield SseEvent(None, "open", {})
                event_id: int | None = None
                event_type = "message"
                data_lines: list[str] = []
                async for raw in resp.content:
                    line = raw.decode("utf-8", errors="replace").rstrip("\r\n")
                    if not line:
                        if data_lines:
                            try:
                                data = json.loads("\n".join(data_lines))
                            except ValueError:
                                data = None
                            if isinstance(data, dict):
                                yield SseEvent(event_id, event_type, data)
                        event_id, event_type, data_lines = None, "message", []
                        continue
                    if line.startswith(":"):
                        continue
                    field, _, value = line.partition(":")
                    value = value.removeprefix(" ")
                    if field == "id":
                        try:
                            event_id = int(value)
                        except ValueError:
                            event_id = None
                    elif field == "event":
                        event_type = value
                    elif field == "data":
                        data_lines.append(value)
        except (aiohttp.ClientError, TimeoutError) as err:
            raise CannotConnect(str(err) or type(err).__name__) from err
