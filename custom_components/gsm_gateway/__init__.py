"""GSM Gateway: SMS, calls and USSD through a USB modem behind gsm-telegram-gateway."""

from __future__ import annotations

from dataclasses import dataclass

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.typing import ConfigType

from .api import GatewayApi
from .const import CONF_TOKEN, CONF_URL, DOMAIN
from .coordinator import GsmCoordinator
from .events import EventListener
from .services import async_setup_services

PLATFORMS = [Platform.SENSOR, Platform.BINARY_SENSOR, Platform.BUTTON, Platform.EVENT, Platform.NOTIFY]


@dataclass
class GsmData:
    """What a loaded config entry keeps."""

    api: GatewayApi
    coordinator: GsmCoordinator
    listener: EventListener
    balance: dict[str, str | None] | None = None  # last answer to the balance USSD code


type GsmConfigEntry = ConfigEntry[GsmData]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the services once for the whole domain."""
    async_setup_services(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: GsmConfigEntry) -> bool:
    """Connect to the gateway and start following its events."""
    api = GatewayApi(async_get_clientsession(hass), entry.data[CONF_URL], entry.data[CONF_TOKEN])
    coordinator = GsmCoordinator(hass, entry, api)
    await coordinator.async_config_entry_first_refresh()
    listener = EventListener(hass, entry, api, coordinator)
    entry.runtime_data = GsmData(api, coordinator, listener)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_reload_on_change))
    listener.start()
    return True


async def async_unload_entry(hass: HomeAssistant, entry: GsmConfigEntry) -> bool:
    """Stop following events and remove the entities."""
    await entry.runtime_data.listener.stop()
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def _reload_on_change(hass: HomeAssistant, entry: GsmConfigEntry) -> None:
    """Recipients are subentries: adding, editing or removing one reloads the entry."""
    await hass.config_entries.async_reload(entry.entry_id)
