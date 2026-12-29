"""Event entities for incoming SMS and calls."""

from __future__ import annotations

from typing import Any

from homeassistant.components.event import EventEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import GsmConfigEntry
from .const import SIGNAL_EVENT
from .entity import GsmEntity


async def async_setup_entry(hass: HomeAssistant, entry: GsmConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    """Add one entity per kind of incoming event."""
    coordinator = entry.runtime_data.coordinator
    async_add_entities(
        [
            IncomingEvent(coordinator, entry.entry_id, "incoming_sms"),
            IncomingEvent(coordinator, entry.entry_id, "incoming_call"),
        ]
    )


class IncomingEvent(GsmEntity, EventEntity):
    """Fires when the gateway reports an SMS or a call; the details are in the attributes."""

    def __init__(self, coordinator, entry_id: str, kind: str) -> None:  # noqa: ANN001
        super().__init__(coordinator, entry_id, kind)
        self._kind = kind
        self._attr_event_types = ["received"]

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()

        @callback
        def _on_event(event_type: str, data: dict[str, Any]) -> None:
            if event_type != self._kind:
                return
            if event_type == "incoming_sms":
                message = data.get("message", {})
                details = {
                    "sender": message.get("sender"),
                    "text": message.get("text"),
                    "received_at": message.get("received_at"),
                }
            else:
                details = {
                    "number": data.get("number"),
                    "rejected": data.get("rejected"),
                    "received_at": data.get("received_at"),
                }
            self._trigger_event("received", details)
            self.async_write_ha_state()

        self.async_on_remove(async_dispatcher_connect(self.hass, SIGNAL_EVENT.format(self._entry_id), _on_event))
