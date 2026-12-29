"""Binary sensors: modem ready, SIM ready, roaming, event stream connected."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import GsmConfigEntry
from .const import SIGNAL_CONNECTED
from .entity import GsmEntity


@dataclass(frozen=True, kw_only=True)
class GsmBinaryDescription(BinarySensorEntityDescription):
    """A flag and how to read it from the coordinator data."""

    value_fn: Callable[[dict[str, Any]], bool | None]


BINARY_SENSORS: tuple[GsmBinaryDescription, ...] = (
    GsmBinaryDescription(
        key="modem_ready",
        device_class=BinarySensorDeviceClass.CONNECTIVITY,
        value_fn=lambda d: d["health"].get("state") == "ready",
    ),
    GsmBinaryDescription(
        key="sim_ready",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda d: d["modem"].get("sim_ready"),
    ),
    GsmBinaryDescription(
        key="data_attached",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda d: d["modem"].get("data_attached"),
    ),
    GsmBinaryDescription(
        key="roaming",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda d: d["modem"].get("roaming"),
    ),
)


async def async_setup_entry(hass: HomeAssistant, entry: GsmConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    """Add the flags and the event stream indicator."""
    data = entry.runtime_data
    async_add_entities(
        [
            *(GsmBinary(data.coordinator, entry.entry_id, d) for d in BINARY_SENSORS),
            StreamConnected(data.coordinator, entry.entry_id, data.listener),
        ]
    )


class GsmBinary(GsmEntity, BinarySensorEntity):
    """One flag from the gateway."""

    entity_description: GsmBinaryDescription

    def __init__(self, coordinator, entry_id: str, description: GsmBinaryDescription) -> None:  # noqa: ANN001
        super().__init__(coordinator, entry_id, description.key)
        self.entity_description = description

    @property
    def is_on(self) -> bool | None:
        return self.entity_description.value_fn(self.coordinator.data)


class StreamConnected(GsmEntity, BinarySensorEntity):
    """On while the permanent event stream to the gateway is open."""

    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator, entry_id: str, listener) -> None:  # noqa: ANN001
        super().__init__(coordinator, entry_id, "event_stream")
        self._listener = listener

    @property
    def is_on(self) -> bool:
        return self._listener.connected

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()

        @callback
        def _changed() -> None:
            self.async_write_ha_state()

        self.async_on_remove(async_dispatcher_connect(self.hass, SIGNAL_CONNECTED.format(self._entry_id), _changed))
