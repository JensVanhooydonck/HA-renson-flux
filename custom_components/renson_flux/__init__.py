"""Renson Flux ventilation, over the unit's local third-party API."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.typing import ConfigType

from .coordinator import DOMAIN, RensonConfigEntry, RensonCoordinator

PLATFORMS = [Platform.BINARY_SENSOR, Platform.SENSOR]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

SPEED = vol.All(vol.Coerce(int), vol.Range(min=0, max=100))
TIMER = vol.All(vol.Coerce(int), vol.Range(min=1))

# service: (schema, payload for PUT /ventilation)
COMMANDS: dict[str, tuple[dict, Callable[[dict[str, Any]], dict[str, Any]]]] = {
    "set_boost": (
        {vol.Optional("speed", default=100): SPEED, vol.Optional("timer", default=30): TIMER},
        lambda d: {"mode": "manual", "percent": d["speed"], "timer": d["timer"]},
    ),
    "set_minimum": (
        {vol.Optional("timer", default=60): TIMER},
        lambda d: {"mode": "manual", "preset": "minimum", "timer": d["timer"]},
    ),
    "set_maximum": (
        {vol.Optional("timer", default=30): TIMER},
        lambda d: {"mode": "manual", "preset": "maximum", "timer": d["timer"]},
    ),
    "set_auto": ({}, lambda d: {"mode": "automatic"}),
}
SLEEP_SCHEMA = vol.Schema(
    {vol.Optional("speed", default=20): SPEED, vol.Optional("timer", default=480): TIMER}
)


def _coordinators(hass: HomeAssistant) -> list[RensonCoordinator]:
    # ponytail: services act on every configured unit; add a device target if anyone runs two.
    coordinators = [
        entry.runtime_data
        for entry in hass.config_entries.async_entries(DOMAIN)
        if entry.state is ConfigEntryState.LOADED
    ]
    if not coordinators:
        raise ServiceValidationError("No Renson Flux unit is set up")
    return coordinators


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the services once, for all units."""

    def command(payload_fn: Callable[[dict[str, Any]], dict[str, Any]]):
        async def handle(call: ServiceCall) -> None:
            for coordinator in _coordinators(hass):
                coordinator.cancel_sleep()
                await coordinator.async_set_ventilation(payload_fn(call.data))

        return handle

    for service, (schema, payload_fn) in COMMANDS.items():
        hass.services.async_register(DOMAIN, service, command(payload_fn), vol.Schema(schema))

    async def handle_sleep(call: ServiceCall) -> None:
        for coordinator in _coordinators(hass):
            coordinator.start_sleep(call.data["speed"], call.data["timer"])

    hass.services.async_register(DOMAIN, "set_sleep", handle_sleep, SLEEP_SCHEMA)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: RensonConfigEntry) -> bool:
    """Set up one Renson unit."""
    coordinator = RensonCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: RensonConfigEntry) -> bool:
    """Unload a unit; a running sleep sequence is cancelled with it."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
