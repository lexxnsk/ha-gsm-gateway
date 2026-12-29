"""Config flow: connect, wrong token, no connection, duplicate, re-authentication."""

from __future__ import annotations

from unittest.mock import MagicMock

from homeassistant.config_entries import SOURCE_USER
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType

from custom_components.gsm_gateway.api import AuthError, CannotConnect, PermissionDenied
from custom_components.gsm_gateway.const import CONF_TOKEN, CONF_URL, DOMAIN

from .conftest import URL


async def _start(hass: HomeAssistant, url: str = "gw.test:8000/") -> dict:
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    return await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_URL: url, CONF_TOKEN: "tok"})


async def test_user_flow_creates_entry(hass: HomeAssistant, api: MagicMock) -> None:
    result = await _start(hass)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {CONF_URL: URL, CONF_TOKEN: "tok"}


async def test_errors_then_success(hass: HomeAssistant, api: MagicMock) -> None:
    for exc, key in ((AuthError("x"), "invalid_auth"), (PermissionDenied("x"), "invalid_auth"), (CannotConnect("x"), "cannot_connect")):
        api.health.side_effect = exc
        result = await _start(hass)
        assert result["type"] is FlowResultType.FORM
        assert result["errors"] == {"base": key}
    api.health.side_effect = None
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_URL: URL, CONF_TOKEN: "tok"})
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_duplicate_aborts(hass: HomeAssistant, api: MagicMock, entry) -> None:
    entry.add_to_hass(hass)
    result = await _start(hass)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_reauth_updates_token(hass: HomeAssistant, api: MagicMock, entry) -> None:
    entry.add_to_hass(hass)
    result = await entry.start_reauth_flow(hass)
    assert result["step_id"] == "reauth_confirm"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_TOKEN: "new"})
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"
    assert entry.data[CONF_TOKEN] == "new"
    await hass.async_block_till_done()
    await hass.config_entries.async_unload(entry.entry_id)


async def test_options_flow_saves_balance_code(hass: HomeAssistant, api: MagicMock, entry) -> None:
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"balance_code": " *124*# "})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options == {"balance_code": "*124*#"}
    await hass.async_block_till_done()
    await hass.config_entries.async_unload(entry.entry_id)
