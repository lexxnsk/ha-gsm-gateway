"""Sensors: signal, operator, network, registration, gateway state, SMS storage."""

from __future__ import annotations

from collections.abc import Callable
import re
from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import SIGNAL_STRENGTH_DECIBELS_MILLIWATT, EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from . import GsmConfigEntry
from .const import CONF_BALANCE_CODE, SIGNAL_BALANCE
from .entity import GsmEntity

# "11.00 zl", "11,50 PLN", "5 USD", "120 руб", "7.5€": the first amount followed by a currency
AMOUNT_RE = re.compile(r"(\d+(?:[.,]\d{1,2})?)\s*(zl|zł|pln|eur|usd|gbp|uah|rub|руб\.?|₽|€|\$|£)", re.IGNORECASE)

HEALTH_STATES = ["starting", "ready", "offline", "recovering", "manual_intervention_required"]


@dataclass(frozen=True, kw_only=True)
class GsmSensorDescription(SensorEntityDescription):
    """A sensor and how to read it from the coordinator data."""

    value_fn: Callable[[dict[str, Any]], Any]
    attrs_fn: Callable[[dict[str, Any]], dict[str, Any]] | None = None
    icon_fn: Callable[[Any], str] | None = None


# The radio mode comes in capitals ("EDGE", "HSPA+"), which icons.json cannot key on, so the icon is picked in code.
_MODE_ICONS = {
    "GSM": "mdi:signal-2g",
    "GPRS": "mdi:signal-2g",
    "EDGE": "mdi:signal-2g",
    "WCDMA": "mdi:signal-3g",
    "HSDPA": "mdi:signal-3g",
    "HSUPA": "mdi:signal-3g",
    "HSPA": "mdi:signal-3g",
    "HSPA+": "mdi:signal-3g",
    "LTE": "mdi:signal-4g",
}


def _mode_icon(value: Any) -> str:  # noqa: ANN401
    return _MODE_ICONS.get(str(value).upper(), "mdi:signal-cellular-3")


def _usage(period: str, field: str = "parts") -> Callable[[dict[str, Any]], Any]:
    def read(data: dict[str, Any]) -> Any:  # noqa: ANN401
        return ((data.get("stats") or {}).get(period) or {}).get(field)

    return read


def _usage_attrs(period: str) -> Callable[[dict[str, Any]], dict[str, Any]]:
    def read(data: dict[str, Any]) -> dict[str, Any]:
        stats = data.get("stats") or {}
        return {"messages": (stats.get(period) or {}).get("messages"), "timezone": stats.get("timezone")}

    return read


SENSORS: tuple[GsmSensorDescription, ...] = (
    *(
        GsmSensorDescription(
            key=f"sms_{period}",
            entity_registry_enabled_default=False,  # on when the gateway reports a value (see the property below)
            native_unit_of_measurement="SMS",
            state_class=SensorStateClass.TOTAL_INCREASING,
            suggested_display_precision=0,
            value_fn=_usage(period),
            attrs_fn=_usage_attrs(period),
        )
        for period in ("today", "month", "year", "total")
    ),
    GsmSensorDescription(
        key="sms_remaining",
        entity_registry_enabled_default=False,
        native_unit_of_measurement="SMS",
        suggested_display_precision=0,
        value_fn=lambda d: (d.get("stats") or {}).get("remaining"),
        attrs_fn=lambda d: {
            "monthly_limit": (d.get("stats") or {}).get("monthly_limit"),
            "month_started_on": (d.get("stats") or {}).get("month_started_on"),
        },
    ),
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
        icon_fn=_mode_icon,
        value_fn=lambda d: d["modem"].get("network_mode") or d["modem"].get("network_technology"),
    ),
    GsmSensorDescription(
        key="registration",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda d: d["modem"].get("registration"),
    ),
    GsmSensorDescription(
        key="spn",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda d: d["modem"].get("spn"),
    ),
    GsmSensorDescription(
        key="smsc",
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        value_fn=lambda d: d["modem"].get("smsc"),
    ),
    GsmSensorDescription(
        key="hardware_version",
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        value_fn=lambda d: d["modem"].get("hardware_version"),
    ),
    GsmSensorDescription(
        key="firmware_detail",
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        value_fn=lambda d: d["modem"].get("firmware_detail"),
    ),
    # IMEI, ICCID and serial number: only an admin token gets them from the gateway; without a value they stay disabled.
    GsmSensorDescription(
        key="imei",
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        value_fn=lambda d: d["modem"].get("imei"),
    ),
    GsmSensorDescription(
        key="iccid",
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        value_fn=lambda d: d["modem"].get("iccid"),
    ),
    GsmSensorDescription(
        key="serial_number",
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        value_fn=lambda d: d["modem"].get("serial_number"),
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
    entities: list[SensorEntity] = [GsmSensor(coordinator, entry.entry_id, description) for description in SENSORS]
    if entry.options.get(CONF_BALANCE_CODE):
        entities.append(BalanceSensor(entry))
    async_add_entities(entities)


class GsmSensor(GsmEntity, SensorEntity):
    """One value from the gateway."""

    entity_description: GsmSensorDescription

    def __init__(self, coordinator, entry_id: str, description: GsmSensorDescription) -> None:  # noqa: ANN001
        super().__init__(coordinator, entry_id, description.key)
        self.entity_description = description

    @property
    def entity_registry_enabled_default(self) -> bool:
        """Off only when the gateway gave no value at creation (for example IMEI to a token without `admin`)."""
        return (
            self.entity_description.entity_registry_enabled_default
            or self.entity_description.value_fn(self.coordinator.data) is not None
        )

    @property
    def native_value(self) -> Any:  # noqa: ANN401
        value = self.entity_description.value_fn(self.coordinator.data)
        if self.entity_description.options and value not in self.entity_description.options:
            return None
        return value

    @property
    def icon(self) -> str | None:
        fn = self.entity_description.icon_fn
        return fn(self.native_value) if fn else super().icon

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        fn = self.entity_description.attrs_fn
        return fn(self.coordinator.data) if fn else None


class BalanceSensor(GsmEntity, SensorEntity, RestoreEntity):
    """The operator's last answer to the balance code (text; kept over restarts, empty until the first press)."""

    def __init__(self, entry: GsmConfigEntry) -> None:
        super().__init__(entry.runtime_data.coordinator, entry.entry_id, "balance")
        self._entry = entry

    def _amount(self) -> tuple[float, str] | None:
        answer = self._entry.runtime_data.balance
        match = AMOUNT_RE.search((answer or {}).get("text") or "")
        return (float(match.group(1).replace(",", ".")), match.group(2)) if match else None

    @property
    def native_value(self) -> float | str | None:
        """The first amount in the answer; the whole answer (cut to 255 characters) when it has none."""
        answer = self._entry.runtime_data.balance
        if not answer:
            return None
        amount = self._amount()
        return amount[0] if amount else (answer["text"] or "")[:255]

    @property
    def native_unit_of_measurement(self) -> str | None:
        amount = self._amount()
        return amount[1] if amount else None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        answer = self._entry.runtime_data.balance
        return {"text": answer["text"]} if answer else None

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        # The answer lives in memory only; the sensor's own last state keeps the text across restarts.
        if self._entry.runtime_data.balance is None and (last := await self.async_get_last_state()):
            if text := last.attributes.get("text"):
                self._entry.runtime_data.balance = {"text": text}

        @callback
        def _changed() -> None:
            self.async_write_ha_state()

        self.async_on_remove(async_dispatcher_connect(self.hass, SIGNAL_BALANCE.format(self._entry.entry_id), _changed))
