"""Base class: every entity belongs to the one "GSM modem" device."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import GsmCoordinator


class GsmEntity(CoordinatorEntity[GsmCoordinator]):
    """Entity with the shared device and a stable unique id."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: GsmCoordinator, entry_id: str, key: str) -> None:
        super().__init__(coordinator)
        self._attr_translation_key = key
        self._attr_unique_id = f"{entry_id}_{key}"
        self._entry_id = entry_id

    @property
    def device_info(self) -> DeviceInfo:
        modem = (self.coordinator.data or {}).get("modem", {})
        manufacturer = modem.get("manufacturer")
        return DeviceInfo(
            identifiers={(DOMAIN, self._entry_id)},
            name="GSM modem",
            manufacturer=manufacturer.title() if manufacturer else None,
            model=modem.get("model"),
            sw_version=modem.get("firmware"),
            configuration_url=self.coordinator.api.base_url,
        )
