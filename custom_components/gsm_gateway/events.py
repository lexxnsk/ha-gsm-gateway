"""A permanent SSE connection that turns gateway events into Home Assistant events."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.storage import Store

from .api import AuthError, GatewayApi, GatewayError
from .const import DOMAIN, EVENT_PREFIX, SIGNAL_CONNECTED, SIGNAL_EVENT, STORE_VERSION
from .coordinator import GsmCoordinator

_LOGGER = logging.getLogger(__name__)

MAX_PAUSE = 60


class EventListener:
    """Follows `/v1/events` and remembers the last processed id, so a restart loses nothing."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        api: GatewayApi,
        coordinator: GsmCoordinator,
    ) -> None:
        self._hass = hass
        self._entry = entry
        self._api = api
        self._coordinator = coordinator
        self._store: Store[dict[str, Any]] = Store(hass, STORE_VERSION, f"{DOMAIN}.{entry.entry_id}")
        self._task: asyncio.Task[None] | None = None
        self.connected = False
        self._cursor: int | None = None

    def start(self) -> None:
        """Run in the background for as long as the config entry is loaded."""
        self._task = self._entry.async_create_background_task(self._hass, self._run(), f"{DOMAIN} events")

    async def stop(self) -> None:
        """Stop following and write the cursor down."""
        if self._task is not None:
            self._task.cancel()
            await asyncio.gather(self._task, return_exceptions=True)
            self._task = None
        self._set_connected(False)
        await self._store.async_save(self._state)

    @property
    def _state(self) -> dict[str, Any]:
        return {"cursor": self._cursor}

    def _set_connected(self, value: bool) -> None:
        if self.connected != value:
            self.connected = value
            async_dispatcher_send(self._hass, SIGNAL_CONNECTED.format(self._entry.entry_id))

    async def _run(self) -> None:
        stored = await self._store.async_load()
        self._cursor = stored.get("cursor") if stored else None
        pause = 1
        while True:
            try:
                if self._cursor is None:
                    # First start: only future events, but pin the position now so none is lost between retries.
                    self._cursor = await self._api.event_cursor()
                    self._store.async_delay_save(lambda: self._state, 1)
                async for event in self._api.stream_events(self._cursor):
                    if event.type == "open":
                        self._set_connected(True)
                        pause = 1
                        continue
                    self._handle(event.id, event.type, event.data)
            except AuthError:
                self._set_connected(False)
                self._entry.async_start_reauth(self._hass)
                return
            except GatewayError as err:
                _LOGGER.debug("Event stream failed: %s", err)
            self._set_connected(False)
            await asyncio.sleep(pause)
            pause = min(pause * 2, MAX_PAUSE)

    def _handle(self, event_id: int | None, event_type: str, data: dict[str, Any]) -> None:
        if event_id is not None:
            self._cursor = event_id
            self._store.async_delay_save(lambda: self._state, 10)
        payload = {**data, "event_id": event_id}
        self._hass.bus.async_fire(f"{EVENT_PREFIX}{event_type}", payload)
        async_dispatcher_send(self._hass, SIGNAL_EVENT.format(self._entry.entry_id), event_type, data)
        if event_type == "health_changed" or (
            event_type == "send_status" and data.get("operation", {}).get("status") in ("sent", "failed")
        ):
            self._hass.async_create_task(self._coordinator.async_request_refresh())
