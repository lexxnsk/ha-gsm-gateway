"""SMS recipients: the subentry form and the notify entities."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from homeassistant.config_entries import ConfigSubentryData
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import HomeAssistantError

from custom_components.gsm_gateway.api import GatewayError
from custom_components.gsm_gateway.const import CONF_TOKEN, CONF_URL, DOMAIN
from pytest_homeassistant_custom_component.common import MockConfigEntry

from .conftest import URL

NUMBER = "+48000000001"


def _entry(*numbers: str) -> MockConfigEntry:
    return MockConfigEntry(
        domain=DOMAIN,
        data={CONF_URL: URL, CONF_TOKEN: "secret"},
        unique_id=URL,
        subentries_data=[
            ConfigSubentryData(data={"number": n}, subentry_type="recipient", title=f"P{i}", unique_id=n)
            for i, n in enumerate(numbers)
        ],
    )


async def _setup(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


async def test_notify_sends_sms(hass: HomeAssistant, api: MagicMock) -> None:
    await _setup(hass, _entry(NUMBER))
    state = hass.states.get("notify.sms_p0")
    assert state is not None
    await hass.services.async_call(
        "notify", "send_message", {"entity_id": "notify.sms_p0", "message": "alarm", "title": "House"}, blocking=True
    )
    api.send_sms.assert_awaited_once_with(NUMBER, "House\nalarm")


async def test_notify_reports_gateway_error(hass: HomeAssistant, api: MagicMock) -> None:
    await _setup(hass, _entry(NUMBER))
    api.send_sms.side_effect = GatewayError("HTTP 403: Outgoing SMS are disabled")
    with pytest.raises(HomeAssistantError, match="disabled"):
        await hass.services.async_call("notify", "send_message", {"entity_id": "notify.sms_p0", "message": "x"}, blocking=True)
    api.send_sms.side_effect = None
    api.send_sms.return_value = {"status": "failed", "error": "CMS 500"}
    with pytest.raises(HomeAssistantError, match="CMS 500"):
        await hass.services.async_call("notify", "send_message", {"entity_id": "notify.sms_p0", "message": "x"}, blocking=True)


async def test_add_recipient_form(hass: HomeAssistant, api: MagicMock) -> None:
    entry = _entry(NUMBER)
    await _setup(hass, entry)
    flow = await hass.config_entries.subentries.async_init((entry.entry_id, "recipient"), context={"source": "user"})
    assert flow["type"] is FlowResultType.FORM

    bad = await hass.config_entries.subentries.async_configure(flow["flow_id"], {"name": "Ya", "number": "12345"})
    assert bad["errors"] == {"base": "invalid_number"}
    dup = await hass.config_entries.subentries.async_configure(flow["flow_id"], {"name": "Ya", "number": "+48 000-000-001"})
    assert dup["errors"] == {"base": "already_configured"}

    done = await hass.config_entries.subentries.async_configure(flow["flow_id"], {"name": "Ya", "number": "+48 000-000-002"})
    assert done["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert hass.states.get("notify.sms_ya") is not None  # the entry reloaded and the new entity exists
    assert {s.unique_id for s in entry.subentries.values()} == {NUMBER, "+48000000002"}


async def test_edit_recipient(hass: HomeAssistant, api: MagicMock) -> None:
    entry = _entry(NUMBER)
    await _setup(hass, entry)
    [subentry_id] = list(entry.subentries)
    flow = await hass.config_entries.subentries.async_init(
        (entry.entry_id, "recipient"), context={"source": "reconfigure", "subentry_id": subentry_id}
    )
    assert flow["type"] is FlowResultType.FORM
    done = await hass.config_entries.subentries.async_configure(flow["flow_id"], {"name": "New", "number": "+48000000009"})
    assert done["type"] is FlowResultType.ABORT
    assert entry.subentries[subentry_id].title == "New"
    assert entry.subentries[subentry_id].data["number"] == "+48000000009"
