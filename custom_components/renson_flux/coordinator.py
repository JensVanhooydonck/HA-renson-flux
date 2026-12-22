"""Polling coordinator, API access and base entity for Renson Flux."""

from __future__ import annotations

import asyncio
from datetime import timedelta
import logging
from typing import Any

import aiohttp

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_API_KEY, CONF_HOST
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import EntityDescription
from homeassistant.helpers.update_coordinator import (
    CoordinatorEntity,
    DataUpdateCoordinator,
    UpdateFailed,
)

DOMAIN = "renson_flux"
ENDPOINTS = ("global", "sensors", "ventilation")
UPDATE_INTERVAL = timedelta(seconds=60)
MAX_TIMER = 120  # longest manual timer (minutes) the unit accepts in one command

_LOGGER = logging.getLogger(__name__)

type RensonConfigEntry = ConfigEntry[RensonCoordinator]


class RensonError(Exception):
    """The unit could not be reached or refused the request."""


class RensonAuthError(RensonError):
    """The unit rejected the API key."""


async def async_api_request(
    session: aiohttp.ClientSession,
    host: str,
    api_key: str,
    method: str,
    path: str,
    payload: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Call the third-party API and return its `data` object."""
    try:
        async with session.request(
            method,
            f"https://{host}/api/v1/thirdparty/{path}",
            headers={"X-API-Key": api_key},
            json=payload,
            timeout=aiohttp.ClientTimeout(total=10),
        ) as resp:
            if resp.status == 401:
                raise RensonAuthError("The Renson unit rejected the API key")
            body = await resp.json(content_type=None)
    except (aiohttp.ClientError, TimeoutError, ValueError) as err:
        raise RensonError(f"Cannot reach the Renson unit at {host}: {err}") from err

    if resp.status >= 400 or not isinstance(body, dict):
        errors = body.get("errors") if isinstance(body, dict) else None
        detail = (errors or [{}])[0].get("detail") or resp.reason
        raise RensonError(f"{method} {path} failed ({resp.status}): {detail}")
    return body.get("data") or {}


class RensonCoordinator(DataUpdateCoordinator[dict[str, dict[str, Any]]]):
    """Polls all three endpoints and sends ventilation commands."""

    config_entry: RensonConfigEntry

    def __init__(self, hass: HomeAssistant, entry: RensonConfigEntry) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=UPDATE_INTERVAL,
        )
        # The unit uses a self-signed certificate.
        self._session = async_get_clientsession(hass, verify_ssl=False)
        self._sleep_task: asyncio.Task | None = None

    async def _request(
        self, method: str, path: str, payload: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        data = self.config_entry.data
        return await async_api_request(
            self._session, data[CONF_HOST], data[CONF_API_KEY], method, path, payload
        )

    async def _async_update_data(self) -> dict[str, dict[str, Any]]:
        try:
            return {path: await self._request("GET", path) for path in ENDPOINTS}
        except RensonError as err:
            raise UpdateFailed(str(err)) from err

    async def async_set_ventilation(self, payload: dict[str, Any]) -> None:
        """Send a ventilation command and show the new state right away."""
        try:
            state = await self._request("PUT", "ventilation", payload)
        except RensonError as err:
            raise HomeAssistantError(str(err)) from err
        if state.get("mode"):
            # The PUT response carries the new ventilation state: no re-poll needed.
            self.async_set_updated_data({**self.data, "ventilation": state})
        else:
            await self.async_request_refresh()

    def cancel_sleep(self) -> None:
        """Stop a running sleep sequence, if any."""
        if self._sleep_task:
            self._sleep_task.cancel()
            self._sleep_task = None

    def start_sleep(self, speed: int, minutes: int) -> None:
        """Hold `speed` for `minutes` (past the unit's timer limit), then go automatic."""
        self.cancel_sleep()
        # Background tasks of a config entry are cancelled when it unloads.
        self._sleep_task = self.config_entry.async_create_background_task(
            self.hass, self._sleep(speed, minutes), f"{DOMAIN} sleep"
        )

    async def _sleep(self, speed: int, minutes: int) -> None:
        try:
            while minutes > 0:
                chunk = min(minutes, MAX_TIMER)
                await self.async_set_ventilation(
                    {"mode": "manual", "percent": speed, "timer": chunk}
                )
                await asyncio.sleep(chunk * 60)
                minutes -= chunk
            await self.async_set_ventilation({"mode": "automatic"})
        except HomeAssistantError as err:
            _LOGGER.error("Sleep sequence stopped: %s", err)


class RensonEntity(CoordinatorEntity[RensonCoordinator]):
    """Base entity: one device per unit, unique IDs kept from version 1."""

    _attr_has_entity_name = True

    def __init__(
        self, coordinator: RensonCoordinator, description: EntityDescription
    ) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        entry = coordinator.config_entry
        self._attr_unique_id = f"renson_flux_{entry.data[CONF_HOST]}_{description.key}"
        details = coordinator.data["global"].get("device_details") or {}
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            manufacturer="Renson",
            model=details.get("device_type"),
            serial_number=details.get("serial"),
            # "Renson" + entity name gives the version-1 entity IDs, e.g. sensor.renson_co2_level.
            name="Renson",
        )
