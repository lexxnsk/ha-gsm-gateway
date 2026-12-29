"""One notify entity per SMS recipient: notify.send_message sends an SMS."""

from __future__ import annotations

from homeassistant.components.notify import NotifyEntity
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import GsmConfigEntry
from .api import GatewayError
from .const import CONF_NUMBER, SUBENTRY_RECIPIENT


async def async_setup_entry(hass: HomeAssistant, entry: GsmConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    """Add an entity for every recipient (a config subentry)."""
    for subentry in entry.subentries.values():
        if subentry.subentry_type == SUBENTRY_RECIPIENT:
            async_add_entities(
                [SmsRecipient(entry, subentry.subentry_id, subentry.title, subentry.data[CONF_NUMBER])],
                config_subentry_id=subentry.subentry_id,
            )


class SmsRecipient(NotifyEntity):
    """Sends the message as an SMS to a fixed number; a title is put in front of the text."""

    _attr_has_entity_name = False

    def __init__(self, entry: GsmConfigEntry, subentry_id: str, name: str, number: str) -> None:
        self._entry = entry
        self._number = number
        self._attr_name = f"SMS: {name}"
        self._attr_unique_id = f"{entry.entry_id}_{subentry_id}"

    async def async_send_message(self, message: str, title: str | None = None) -> None:
        text = f"{title}\n{message}" if title else message
        try:
            operation = await self._entry.runtime_data.api.send_sms(self._number, text)
        except GatewayError as err:
            raise HomeAssistantError(str(err)) from err
        if operation.get("status") == "failed":
            raise HomeAssistantError(f"The modem could not send the SMS: {operation.get('error')}")
