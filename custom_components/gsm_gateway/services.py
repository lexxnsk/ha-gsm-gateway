"""Services: send an SMS, run a USSD code, answer or close a USSD session."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import config_validation as cv

from .api import GatewayApi, GatewayError
from .const import DOMAIN

ATTR_ENTRY = "config_entry_id"

SEND_SMS_SCHEMA = vol.Schema(
    {
        vol.Optional(ATTR_ENTRY): cv.string,
        vol.Required("recipient"): cv.string,
        vol.Required("message"): cv.string,
    }
)
USSD_SCHEMA = vol.Schema({vol.Optional(ATTR_ENTRY): cv.string, vol.Required("code"): cv.string})
REPLY_SCHEMA = vol.Schema({vol.Optional(ATTR_ENTRY): cv.string, vol.Required("text"): cv.string})
CANCEL_SCHEMA = vol.Schema({vol.Optional(ATTR_ENTRY): cv.string})


def _api(hass: HomeAssistant, call: ServiceCall) -> GatewayApi:
    entries = [e for e in hass.config_entries.async_entries(DOMAIN) if e.state is ConfigEntryState.LOADED]
    wanted = call.data.get(ATTR_ENTRY)
    if wanted:
        entries = [e for e in entries if e.entry_id == wanted]
    if not entries:
        raise ServiceValidationError("No loaded GSM Gateway entry matches")
    if len(entries) > 1:
        raise ServiceValidationError("Several gateways are configured: pass config_entry_id")
    return entries[0].runtime_data.api


async def _run(coro: Any) -> Any:  # noqa: ANN401
    try:
        return await coro
    except GatewayError as err:
        raise HomeAssistantError(str(err)) from err


def async_setup_services(hass: HomeAssistant) -> None:
    """Register the services of the domain."""

    async def send_sms(call: ServiceCall) -> dict[str, Any]:
        op = await _run(_api(hass, call).send_sms(call.data["recipient"], call.data["message"]))
        return {"id": op.get("id"), "status": op.get("status"), "error": op.get("error")}

    async def send_ussd(call: ServiceCall) -> dict[str, Any]:
        return _ussd_result(await _run(_api(hass, call).ussd(call.data["code"])))

    async def ussd_reply(call: ServiceCall) -> dict[str, Any]:
        return _ussd_result(await _run(_api(hass, call).ussd_reply(call.data["text"])))

    async def ussd_cancel(call: ServiceCall) -> None:
        await _run(_api(hass, call).ussd_cancel())

    hass.services.async_register(DOMAIN, "send_sms", send_sms, SEND_SMS_SCHEMA, supports_response=SupportsResponse.OPTIONAL)
    hass.services.async_register(DOMAIN, "send_ussd", send_ussd, USSD_SCHEMA, supports_response=SupportsResponse.OPTIONAL)
    hass.services.async_register(DOMAIN, "ussd_reply", ussd_reply, REPLY_SCHEMA, supports_response=SupportsResponse.OPTIONAL)
    hass.services.async_register(DOMAIN, "ussd_cancel", ussd_cancel, CANCEL_SCHEMA)


def _ussd_result(answer: dict[str, Any]) -> dict[str, Any]:
    return {"text": answer.get("text"), "status": answer.get("status"), "session_open": answer.get("session_open")}
