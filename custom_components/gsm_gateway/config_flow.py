"""Set up and re-authenticate the integration from the UI."""

from __future__ import annotations

from collections.abc import Mapping
import re
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    ConfigSubentryFlow,
    OptionsFlow,
    SubentryFlowResult,
)
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import TextSelector, TextSelectorConfig, TextSelectorType

from .api import AuthError, CannotConnect, GatewayApi, GatewayError, PermissionDenied
from .const import CONF_BALANCE_CODE, CONF_NAME, CONF_NUMBER, CONF_TOKEN, CONF_URL, DOMAIN, SUBENTRY_RECIPIENT

TOKEN_SELECTOR = TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))


def normalize_url(url: str) -> str:
    """`192.168.1.10:8000/` -> `http://192.168.1.10:8000`."""
    url = url.strip().rstrip("/")
    return url if "://" in url else f"http://{url}"


async def _validate(hass: Any, url: str, token: str) -> str | None:
    """Return an error key, or None when the token has the rights the integration needs."""
    api = GatewayApi(async_get_clientsession(hass), url, token)
    try:
        await api.health()
        await api.modem()
        await api.event_cursor()
    except (AuthError, PermissionDenied):
        return "invalid_auth"
    except CannotConnect:
        return "cannot_connect"
    except GatewayError:
        return "unknown"
    return None


class GsmGatewayConfigFlow(ConfigFlow, domain=DOMAIN):
    """Ask for the gateway address and a token."""

    VERSION = 1

    @classmethod
    @callback
    def async_get_supported_subentry_types(cls, config_entry: ConfigEntry) -> dict[str, type[ConfigSubentryFlow]]:
        return {SUBENTRY_RECIPIENT: RecipientSubentryFlow}

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> GsmGatewayOptionsFlow:
        return GsmGatewayOptionsFlow()

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            url = normalize_url(user_input[CONF_URL])
            error = await _validate(self.hass, url, user_input[CONF_TOKEN])
            if error is None:
                await self.async_set_unique_id(url)
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title="GSM Gateway",
                    data={CONF_URL: url, CONF_TOKEN: user_input[CONF_TOKEN]},
                )
            errors["base"] = error
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_URL, default=(user_input or {}).get(CONF_URL, "http://")): str,
                    vol.Required(CONF_TOKEN): TOKEN_SELECTOR,
                }
            ),
            errors=errors,
        )

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        entry = self._get_reauth_entry()
        if user_input is not None:
            error = await _validate(self.hass, entry.data[CONF_URL], user_input[CONF_TOKEN])
            if error is None:
                return self.async_update_reload_and_abort(entry, data_updates={CONF_TOKEN: user_input[CONF_TOKEN]})
            errors["base"] = error
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema({vol.Required(CONF_TOKEN): TOKEN_SELECTOR}),
            errors=errors,
        )


class GsmGatewayOptionsFlow(OptionsFlow):
    """The USSD code that asks for the SIM balance (empty: no balance entities)."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(data={CONF_BALANCE_CODE: user_input.get(CONF_BALANCE_CODE, "").strip()})
        current = self.config_entry.options.get(CONF_BALANCE_CODE, "")
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema({vol.Optional(CONF_BALANCE_CODE, default=current): str}),
        )


NUMBER_RE = re.compile(r"^\+\d{8,15}$")


def normalize_number(number: str) -> str:
    """`+48 123-456-789` -> `+48123456789`."""
    return re.sub(r"[\s\-().]", "", number)


class RecipientSubentryFlow(ConfigSubentryFlow):
    """Add or edit an SMS recipient: a name and a phone number in international form."""

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> SubentryFlowResult:
        return await self._form("user", user_input)

    async def async_step_reconfigure(self, user_input: dict[str, Any] | None = None) -> SubentryFlowResult:
        return await self._form("reconfigure", user_input)

    async def _form(self, step_id: str, user_input: dict[str, Any] | None) -> SubentryFlowResult:
        errors: dict[str, str] = {}
        reconfigure = step_id == "reconfigure"
        subentry = self._get_reconfigure_subentry() if reconfigure else None
        if user_input is not None:
            name = user_input[CONF_NAME].strip()
            number = normalize_number(user_input[CONF_NUMBER])
            taken = {s.unique_id for s in self._get_entry().subentries.values() if s is not subentry}
            if not name or not NUMBER_RE.match(number):
                errors["base"] = "invalid_number"
            elif number in taken:
                errors["base"] = "already_configured"
            elif subentry is not None:
                return self.async_update_and_abort(
                    self._get_entry(), subentry, title=name, unique_id=number, data={CONF_NUMBER: number}
                )
            else:
                return self.async_create_entry(title=name, data={CONF_NUMBER: number}, unique_id=number)
        current = subentry.data if subentry else {}
        return self.async_show_form(
            step_id=step_id,
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_NAME, default=(user_input or {}).get(CONF_NAME, subentry.title if subentry else "")): str,
                    vol.Required(CONF_NUMBER, default=(user_input or {}).get(CONF_NUMBER, current.get(CONF_NUMBER, "+"))): str,
                }
            ),
            errors=errors,
        )
