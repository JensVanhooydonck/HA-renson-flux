"""Health flags from the unit's /global endpoint."""

from __future__ import annotations

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .coordinator import RensonConfigEntry, RensonEntity

# Each key is the field name in the /global response.
BINARY_SENSORS = (
    BinarySensorEntityDescription(
        key="operational",
        translation_key="operational",
        device_class=BinarySensorDeviceClass.RUNNING,
    ),
    BinarySensorEntityDescription(
        key="error",
        translation_key="error",
        device_class=BinarySensorDeviceClass.PROBLEM,
    ),
    BinarySensorEntityDescription(
        key="filter_warning",
        translation_key="filter_warning",
        icon="mdi:air-filter",
        device_class=BinarySensorDeviceClass.PROBLEM,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: RensonConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the binary sensors."""
    async_add_entities(
        RensonBinarySensor(entry.runtime_data, desc) for desc in BINARY_SENSORS
    )


class RensonBinarySensor(RensonEntity, BinarySensorEntity):
    """A true/false flag read from the unit."""

    @property
    def is_on(self) -> bool | None:
        return self.coordinator.data["global"].get(self.entity_description.key)
