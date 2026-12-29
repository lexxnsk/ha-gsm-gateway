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
    """Holds `modem` (GET /v1/modem), `health` (GET /v1/health) and `stats` (GET /v1/stats, None on an older gateway)."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, api: GatewayApi) -> None:
        super().__init__(hass, _LOGGER, config_entry=entry, name=DOMAIN, update_interval=SCAN_INTERVAL)
        self.api = api

    async def _async_update_data(self) -> dict[str, Any]:
        try:
            data: dict[str, Any] = {"modem": await self.api.modem(), "health": (await self.api.health())["health"]}
        except AuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except GatewayError as err:
            raise UpdateFailed(str(err)) from err
        try:
            data["stats"] = await self.api.stats()
        except GatewayError as err:  # a gateway without counters (404) or a token without the right: the rest still works
            _LOGGER.debug("SMS counters are not available: %s", err)
            data["stats"] = None
        return data
