"""Polling of the modem and gateway state."""

from __future__ import annotations

from datetime import timedelta
import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import AuthError, GatewayApi, GatewayError
from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

SCAN_INTERVAL = timedelta(minutes=5)


class GsmCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Holds `modem` (GET /v1/modem) and `health` (GET /v1/health)."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, api: GatewayApi) -> None:
        super().__init__(hass, _LOGGER, config_entry=entry, name=DOMAIN, update_interval=SCAN_INTERVAL)
        self.api = api

    async def _async_update_data(self) -> dict[str, Any]:
        try:
            return {"modem": await self.api.modem(), "health": (await self.api.health())["health"]}
        except AuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except GatewayError as err:
            raise UpdateFailed(str(err)) from err
