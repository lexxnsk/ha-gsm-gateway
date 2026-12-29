"""Setup, entities, the event stream, the stored cursor and the services."""

from __future__ import annotations

import asyncio
from unittest.mock import MagicMock

import pytest

from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.exceptions import HomeAssistantError

from custom_components.gsm_gateway.api import GatewayError, SseEvent
from custom_components.gsm_gateway.const import DOMAIN
from homeassistant.core import State
from pytest_homeassistant_custom_component.common import async_capture_events, mock_restore_cache

SMS = {"type": "incoming_sms", "message": {"sender": "+48000000001", "text": "hi", "received_at": "2026-12-29T10:00:00Z"}}


async def _settle(hass: HomeAssistant) -> None:
    for _ in range(5):
        await hass.async_block_till_done()
        await asyncio.sleep(0)


async def test_entities(hass: HomeAssistant, api: MagicMock, entry) -> None:
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await _settle(hass)
    assert hass.states.get("sensor.gsm_gateway_signal_strength").state == "-77"
    assert hass.states.get("sensor.gsm_gateway_operator").state == "Orange"
    assert hass.states.get("sensor.gsm_gateway_network_type").state == "EDGE"
    assert hass.states.get("sensor.gsm_gateway_gateway_state").state == "ready"
    assert hass.states.get("sensor.gsm_gateway_sms_in_storage").attributes["capacity"] == 25
    assert hass.states.get("binary_sensor.gsm_gateway_modem_state").state == "on"
    assert hass.states.get("binary_sensor.gsm_gateway_gateway_connection").state == "on"
    assert hass.states.get("sensor.gsm_gateway_sim_operator_name").state == "Orange"
    assert hass.states.get("binary_sensor.gsm_gateway_packet_data").state == "on"
    # the gateway gave IMEI and hardware version (an admin token), so those are enabled; no ICCID was given, so it is off
    assert hass.states.get("sensor.gsm_gateway_imei").state == "123456789012347"
    assert hass.states.get("sensor.gsm_gateway_hardware_version").state == "CH2E303SM"
    assert hass.states.get("sensor.gsm_gateway_iccid") is None
    assert er.async_get(hass).async_get("sensor.gsm_gateway_iccid").disabled_by is er.RegistryEntryDisabler.INTEGRATION


async def test_device_info(hass: HomeAssistant, api: MagicMock, entry) -> None:
    from homeassistant.helpers import device_registry as dr

    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await _settle(hass)
    [device] = dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)
    assert (device.manufacturer, device.model, device.model_id) == ("Huawei", "E171", None)
    assert (device.hw_version, device.sw_version, device.serial_number) == ("CH2E303SM", "21.157.00.01.143", "SN0000000001")


async def test_incoming_sms_and_cursor(hass: HomeAssistant, api: MagicMock, entry, hass_storage) -> None:
    fired = async_capture_events(hass, "gsm_gateway_incoming_sms")
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await _settle(hass)
    api.stream_events.assert_called_with(3)  # first start: the journal tail from event_cursor()
    api.push(SseEvent(8, "incoming_sms", SMS))
    await _settle(hass)
    assert fired[0].data["message"]["text"] == "hi"
    assert fired[0].data["event_id"] == 8
    state = hass.states.get("event.gsm_gateway_incoming_sms")
    assert state.attributes["sender"] == "+48000000001"
    await hass.config_entries.async_unload(entry.entry_id)
    assert hass_storage[f"{DOMAIN}.{entry.entry_id}"]["data"] == {"cursor": 8}


async def test_resumes_from_stored_cursor(hass: HomeAssistant, api: MagicMock, entry, hass_storage) -> None:
    hass_storage[f"{DOMAIN}.{entry.entry_id}"] = {"version": 1, "key": f"{DOMAIN}.{entry.entry_id}", "data": {"cursor": 41}}
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await _settle(hass)
    api.stream_events.assert_called_with(41)
    api.event_cursor.assert_not_called()


async def test_health_changed_refreshes(hass: HomeAssistant, api: MagicMock, entry) -> None:
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await _settle(hass)
    api.health.return_value = {"health": {"state": "offline", "detail": "unplugged"}, "modem": {}}
    api.push(SseEvent(9, "health_changed", {"type": "health_changed", "health": {"state": "offline"}}))
    await _settle(hass)
    assert hass.states.get("sensor.gsm_gateway_gateway_state").state == "offline"
    assert hass.states.get("binary_sensor.gsm_gateway_modem_state").state == "off"


async def test_services(hass: HomeAssistant, api: MagicMock, entry) -> None:
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await _settle(hass)
    result = await hass.services.async_call(
        DOMAIN, "send_sms", {"recipient": "+48000000001", "message": "yo"}, blocking=True, return_response=True
    )
    api.send_sms.assert_awaited_once_with("+48000000001", "yo")
    assert result == {"id": "op-1", "status": "sent", "error": None}
    result = await hass.services.async_call(DOMAIN, "send_ussd", {"code": "*100#"}, blocking=True, return_response=True)
    assert result["text"] == "Saldo: 10 zl"
    await hass.services.async_call(DOMAIN, "ussd_cancel", {}, blocking=True)
    api.ussd_cancel.assert_awaited_once()


async def test_service_error_is_reported(hass: HomeAssistant, api: MagicMock, entry) -> None:
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await _settle(hass)
    api.send_sms.side_effect = GatewayError("HTTP 403: Outgoing SMS are disabled")
    with pytest.raises(HomeAssistantError, match="disabled"):
        await hass.services.async_call(DOMAIN, "send_sms", {"recipient": "+48000000001", "message": "x"}, blocking=True)


async def test_balance_button_and_sensor(hass: HomeAssistant, api: MagicMock, entry) -> None:
    entry.add_to_hass(hass)
    hass.config_entries.async_update_entry(entry, options={"balance_code": "*124*#"})
    assert await hass.config_entries.async_setup(entry.entry_id)
    await _settle(hass)
    button = "button.gsm_gateway_check_balance"
    sensor = "sensor.gsm_gateway_sim_balance"
    assert hass.states.get(sensor).state == "unknown"
    await hass.services.async_call("button", "press", {"entity_id": button}, blocking=True)
    api.ussd.assert_awaited_once_with("*124*#")
    state = hass.states.get(sensor)
    assert state.state == "10.0"
    assert state.attributes["unit_of_measurement"] == "zl"
    assert state.attributes["text"] == "Saldo: 10 zl"  # the whole answer stays in the attribute


async def test_no_balance_entities_without_code(hass: HomeAssistant, api: MagicMock, entry) -> None:
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await _settle(hass)
    assert hass.states.get("button.gsm_gateway_check_balance") is None
    assert hass.states.get("sensor.gsm_gateway_sim_balance") is None


async def test_balance_is_restored_after_restart(hass: HomeAssistant, api: MagicMock, entry) -> None:
    mock_restore_cache(hass, [State("sensor.gsm_gateway_sim_balance", "10.0", {"text": "Saldo: 10 zl"})])
    entry.add_to_hass(hass)
    hass.config_entries.async_update_entry(entry, options={"balance_code": "*124*#"})
    assert await hass.config_entries.async_setup(entry.entry_id)
    await _settle(hass)
    state = hass.states.get("sensor.gsm_gateway_sim_balance")
    assert state.state == "10.0"  # no button press needed
    assert state.attributes["unit_of_measurement"] == "zl"
    assert state.attributes["text"] == "Saldo: 10 zl"
