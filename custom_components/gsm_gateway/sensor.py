"""Sensors: signal, operator, network, registration, gateway state, SMS storage."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import SIGNAL_STRENGTH_DECIBELS_MILLIWATT, EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import GsmConfigEntry
from .entity import GsmEntity

HEALTH_STATES = ["starting", "ready", "offline", "recovering", "manual_intervention_required"]


@dataclass(frozen=True, kw_only=True)
class GsmSensorDescription(SensorEntityDescription):
    """A sensor and how to read it from the coordinator data."""

    value_fn: Callable[[dict[str, Any]], Any]
    attrs_fn: Callable[[dict[str, Any]], dict[str, Any]] | None = None


SENSORS: tuple[GsmSensorDescription, ...] = (
    GsmSensorDescription(
        key="signal",
        device_class=SensorDeviceClass.SIGNAL_STRENGTH,
        native_unit_of_measurement=SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda d: d["modem"].get("signal_dbm"),
    ),
    GsmSensorDescription(key="operator", value_fn=lambda d: d["modem"].get("operator")),
    GsmSensorDescription(
        key="network_mode",
        value_fn=lambda d: d["modem"].get("network_mode") or d["modem"].get("network_technology"),
    ),
    GsmSensorDescription(
        key="registration",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda d: d["modem"].get("registration"),
    ),
    GsmSensorDescription(
        key="gateway_state",
        device_class=SensorDeviceClass.ENUM,
        options=HEALTH_STATES,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda d: d["health"].get("state"),
        attrs_fn=lambda d: {"detail": d["health"].get("detail")},
    ),
    GsmSensorDescription(
        key="sms_stored",
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda d: d["modem"].get("sms_used"),
        attrs_fn=lambda d: {"capacity": d["modem"].get("sms_capacity"), "storage": d["modem"].get("sms_storage")},
    ),
)


async def async_setup_entry(hass: HomeAssistant, entry: GsmConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    """Add the sensors."""
    coordinator = entry.runtime_data.coordinator
    async_add_entities(GsmSensor(coordinator, entry.entry_id, description) for description in SENSORS)


class GsmSensor(GsmEntity, SensorEntity):
    """One value from the gateway."""

    entity_description: GsmSensorDescription

    def __init__(self, coordinator, entry_id: str, description: GsmSensorDescription) -> None:  # noqa: ANN001
        super().__init__(coordinator, entry_id, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> Any:  # noqa: ANN401
        value = self.entity_description.value_fn(self.coordinator.data)
        if self.entity_description.options and value not in self.entity_description.options:
            return None
        return value

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        fn = self.entity_description.attrs_fn
        return fn(self.coordinator.data) if fn else None
