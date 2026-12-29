"""Counters of sent SMS: sensors, an older gateway, refresh after a send."""

from __future__ import annotations

from unittest.mock import MagicMock

from homeassistant.core import HomeAssistant

from custom_components.gsm_gateway.api import GatewayError
from custom_components.gsm_gateway.api import SseEvent

from .test_init import _settle


async def test_counters_are_sensors(hass: HomeAssistant, api: MagicMock, entry) -> None:
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    today = hass.states.get("sensor.gsm_gateway_sms_sent_today")
    assert today.state == "4" and today.attributes["messages"] == 1
    assert today.attributes["unit_of_measurement"] == "SMS"
    assert hass.states.get("sensor.gsm_gateway_sms_sent_this_month").state == "9"
    assert hass.states.get("sensor.gsm_gateway_sms_sent_this_year").state == "25"
    assert hass.states.get("sensor.gsm_gateway_sms_sent_in_total").state == "25"
    left = hass.states.get("sensor.gsm_gateway_sms_left_this_month")
    assert left.state == "91" and left.attributes["monthly_limit"] == 100


async def test_an_older_gateway_has_no_counters_but_everything_else_works(
    hass: HomeAssistant, api: MagicMock, entry
) -> None:
    api.stats.side_effect = GatewayError("HTTP 404: Not Found")
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert hass.states.get("sensor.gsm_gateway_signal_strength").state == "-77"
    assert hass.states.get("sensor.gsm_gateway_sms_sent_today") is None  # off by default: no value at creation


async def test_no_limit_means_no_remaining_value(hass: HomeAssistant, api: MagicMock, entry) -> None:
    api.stats.return_value = {**(await api.stats()), "monthly_limit": None, "remaining": None}
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert hass.states.get("sensor.gsm_gateway_sms_left_this_month") is None  # off by default: nothing to show
    assert hass.states.get("sensor.gsm_gateway_sms_sent_today").state == "4"


async def test_counters_refresh_after_a_message_is_sent(hass: HomeAssistant, api: MagicMock, entry) -> None:
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await _settle(hass)
    api.stats.return_value = {**(await api.stats()), "today": {"messages": 2, "parts": 7}}

    api.push(SseEvent(10, "send_status", {"type": "send_status", "operation": {"id": "x", "status": "sent"}}))
    await _settle(hass)

    assert hass.states.get("sensor.gsm_gateway_sms_sent_today").state == "7"
