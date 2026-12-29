"""The REST and SSE client against a mocked HTTP server."""

from __future__ import annotations

import pytest

from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from custom_components.gsm_gateway.api import AuthError, GatewayApi, GatewayError, PermissionDenied

from .conftest import URL

SSE = (
    b": ping\n\n"
    b"id: 5\nevent: incoming_sms\ndata: {\"type\": \"incoming_sms\",\n"
    b"data:  \"message\": {\"sender\": \"+48000000001\", \"text\": \"a\"}}\n\n"
    b"id: x\nevent: bad\ndata: not json\n\n"
    b"id: 6\nevent: incoming_call\ndata: {\"type\": \"incoming_call\", \"number\": \"+48000000002\"}\n\n"
)


async def test_stream_parses_events(hass: HomeAssistant, aioclient_mock) -> None:
    aioclient_mock.get(f"{URL}/v1/events", content=SSE)
    api = GatewayApi(async_get_clientsession(hass), URL, "tok")
    events = [e async for e in api.stream_events(4)]
    assert [(e.id, e.type) for e in events] == [(None, "open"), (5, "incoming_sms"), (6, "incoming_call")]
    assert events[1].data["message"]["text"] == "a"
    assert aioclient_mock.mock_calls[0][3]["Last-Event-ID"] == "4"
    assert aioclient_mock.mock_calls[0][3]["Authorization"] == "Bearer tok"


@pytest.mark.parametrize(("status", "exc"), [(401, AuthError), (403, PermissionDenied), (500, GatewayError)])
async def test_error_statuses(hass: HomeAssistant, aioclient_mock, status: int, exc: type[Exception]) -> None:
    aioclient_mock.get(f"{URL}/v1/modem", status=status, json={"detail": "nope"})
    api = GatewayApi(async_get_clientsession(hass), URL, "tok")
    with pytest.raises(exc, match="nope"):
        await api.modem()


async def test_send_sms_body(hass: HomeAssistant, aioclient_mock) -> None:
    aioclient_mock.post(f"{URL}/v1/messages", json={"id": "1", "status": "sent"})
    api = GatewayApi(async_get_clientsession(hass), URL + "/", "tok")
    assert (await api.send_sms("+48000000001", "hi"))["status"] == "sent"
    assert aioclient_mock.mock_calls[0][2] == {"recipient": "+48000000001", "text": "hi"}
