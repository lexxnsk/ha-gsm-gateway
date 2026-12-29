"""Button that asks the operator for the SIM balance."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import GsmConfigEntry
from .api import GatewayError
from .const import CONF_BALANCE_CODE, SIGNAL_BALANCE
from .entity import GsmEntity


async def async_setup_entry(hass: HomeAssistant, entry: GsmConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    """Add the button when a balance code is configured in the options."""
    if entry.options.get(CONF_BALANCE_CODE):
        async_add_entities([CheckBalanceButton(entry)])


class CheckBalanceButton(GsmEntity, ButtonEntity):
    """Sends the configured USSD code; the answer shows in the "SIM balance" sensor."""

    def __init__(self, entry: GsmConfigEntry) -> None:
        super().__init__(entry.runtime_data.coordinator, entry.entry_id, "check_balance")
        self._entry = entry

    async def async_press(self) -> None:
        data = self._entry.runtime_data
        try:
            answer = await data.api.ussd(self._entry.options[CONF_BALANCE_CODE])
        except GatewayError as err:
            raise HomeAssistantError(str(err)) from err
        data.balance = {"text": answer.get("text")}
        async_dispatcher_send(self.hass, SIGNAL_BALANCE.format(self._entry.entry_id))
