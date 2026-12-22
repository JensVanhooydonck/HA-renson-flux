"""Config flow for Renson Flux."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_API_KEY, CONF_HOST
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .coordinator import DOMAIN, RensonAuthError, RensonError, async_api_request

DATA_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_HOST, default="192.168.1.11"): str,
        vol.Required(CONF_API_KEY): str,
    }
)


class RensonConfigFlow(ConfigFlow, domain=DOMAIN):
    """Ask for the unit's IP address and API key."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            try:
                info = await async_api_request(
                    async_get_clientsession(self.hass, verify_ssl=False),
                    user_input[CONF_HOST],
                    user_input[CONF_API_KEY],
                    "GET",
                    "global",
                )
            except RensonAuthError:
                errors["base"] = "invalid_auth"
            except RensonError:
                errors["base"] = "cannot_connect"
            else:
                serial = (info.get("device_details") or {}).get("serial")
                await self.async_set_unique_id(serial or user_input[CONF_HOST])
                self._abort_if_unique_id_configured()
                return self.async_create_entry(title="Renson Flux", data=user_input)

        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(DATA_SCHEMA, user_input),
            errors=errors,
        )
