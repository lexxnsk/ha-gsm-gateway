"""Shared fixtures: a fake gateway client with a controllable event stream."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Generator
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from custom_components.gsm_gateway.api import SseEvent
from custom_components.gsm_gateway.const import CONF_TOKEN, CONF_URL, DOMAIN
from pytest_homeassistant_custom_component.common import MockConfigEntry

URL = "http://gw.test:8000"

MODEM: dict[str, Any] = {
    "manufacturer": None,
    "hardware_version": "CH2E303SM",
    "serial_number": "SN0000000001",
    "model": "E171",
    "firmware": "21.157.00.01.143",
    "sim_ready": True,
    "operator": "Orange",
    "network_mode": "EDGE",
    "registration": "registered_home",
    "signal_dbm": -77,
    "roaming": False,
    "sms_used": 3,
    "sms_capacity": 25,
    "sms_storage": "SM",
    "spn": "Orange",
    "data_attached": True,
    "imei": "123456789012347",
}
STATS: dict[str, Any] = {
    "timezone": "Europe/Warsaw",
    "today": {"messages": 1, "parts": 4},
    "month": {"messages": 3, "parts": 9},
    "year": {"messages": 10, "parts": 25},
    "total": {"messages": 10, "parts": 25},
    "month_started_on": "2026-12-01",
    "monthly_limit": 100,
    "remaining": 91,
}
HEALTH: dict[str, Any] = {"health": {"state": "ready", "detail": None}, "modem": {}}


@pytest.fixture(autouse=True)
def _enable_custom_integrations(enable_custom_integrations: None) -> None:
    """Let Home Assistant load custom_components from this repository."""


@pytest.fixture
def api() -> Generator[MagicMock]:
    """A fake GatewayApi; push events with `api.push(SseEvent(...))`."""
    queue: asyncio.Queue[SseEvent | None] = asyncio.Queue()
    fake = MagicMock()
    fake.base_url = URL
    fake.health = AsyncMock(return_value=HEALTH)
    fake.modem = AsyncMock(return_value=MODEM)
    fake.stats = AsyncMock(return_value=STATS)
    fake.event_cursor = AsyncMock(return_value=3)
    fake.send_sms = AsyncMock(return_value={"id": "op-1", "status": "sent", "error": None})
    fake.ussd = AsyncMock(return_value={"text": "Saldo: 10 zl", "status": 0, "session_open": False})
    fake.ussd_reply = AsyncMock(return_value={"text": "ok", "status": 0, "session_open": False})
    fake.ussd_cancel = AsyncMock(return_value=None)

    async def stream(last_id: int | None) -> AsyncIterator[SseEvent]:
        yield SseEvent(None, "open", {})
        while (event := await queue.get()) is not None:
            yield event

    fake.stream_events = MagicMock(side_effect=stream)
    fake.push = queue.put_nowait
    with (
        patch("custom_components.gsm_gateway.GatewayApi", return_value=fake),
        patch("custom_components.gsm_gateway.config_flow.GatewayApi", return_value=fake),
    ):
        yield fake


@pytest.fixture
def entry() -> MockConfigEntry:
    return MockConfigEntry(domain=DOMAIN, data={CONF_URL: URL, CONF_TOKEN: "secret"}, unique_id=URL)
