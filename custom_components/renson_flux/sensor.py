"""Sensors for Renson Flux."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import PERCENTAGE, EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.typing import StateType

from .coordinator import RensonConfigEntry, RensonEntity

Data = dict[str, dict[str, Any]]


@dataclass(frozen=True, kw_only=True)
class RensonSensorDescription(SensorEntityDescription):
    """Sensor description with a function that reads the value."""

    value_fn: Callable[[Data], StateType]


def _level(sensor: str) -> Callable[[Data], StateType]:
    def value(data: Data) -> StateType:
        level = (data["sensors"].get(sensor) or {}).get("level")
        return None if level == "unknown" else level

    return value


def _mode(data: Data) -> StateType:
    ventilation = data["ventilation"]
    if ventilation.get("mode") == "manual" and ventilation.get("preset") in (
        "minimum",
        "maximum",
    ):
        return ventilation["preset"]
    return ventilation.get("mode")


def _limit(name: str) -> Callable[[Data], StateType]:
    return lambda data: (data["ventilation"].get("limits") or {}).get(name)


LEVELS = ["low", "medium", "high"]

# Keys of the first five are part of the unique IDs from version 1: do not rename them.
SENSORS = (
    RensonSensorDescription(
        key="co2",
        translation_key="co2",
        icon="mdi:molecule-co2",
        device_class=SensorDeviceClass.ENUM,
        options=LEVELS,
        value_fn=_level("co2"),
    ),
    RensonSensorDescription(
        key="voc",
        translation_key="voc",
        icon="mdi:air-filter",
        device_class=SensorDeviceClass.ENUM,
        options=LEVELS,
        value_fn=_level("voc"),
    ),
    RensonSensorDescription(
        key="humidity",
        translation_key="humidity",
        icon="mdi:water-percent",
        device_class=SensorDeviceClass.ENUM,
        options=["too_low", "medium_low", "normal", "medium_high", "too_high"],
        value_fn=_level("humidity"),
    ),
    RensonSensorDescription(
        key="mode",
        translation_key="active_mode",
        icon="mdi:fan",
        device_class=SensorDeviceClass.ENUM,
        options=["automatic", "manual", "minimum", "maximum"],
        value_fn=_mode,
    ),
    RensonSensorDescription(
        key="breeze",
        translation_key="breeze",
        icon="mdi:weather-windy",
        device_class=SensorDeviceClass.ENUM,
        options=["active", "off"],
        # The unit only reports breeze in automatic mode.
        value_fn=lambda data: (
            "active"
            if (data["ventilation"].get("breeze") or {}).get("enable")
            else "off"
        ),
    ),
    RensonSensorDescription(
        key="fan_speed",
        translation_key="fan_speed",
        icon="mdi:fan",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        # The unit only reports the percentage in manual mode.
        value_fn=lambda data: data["ventilation"].get("percent"),
    ),
    RensonSensorDescription(
        key="lower_limit",
        translation_key="lower_limit",
        icon="mdi:fan-chevron-down",
        native_unit_of_measurement=PERCENTAGE,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=_limit("lower_percent"),
    ),
    RensonSensorDescription(
        key="upper_limit",
        translation_key="upper_limit",
        icon="mdi:fan-chevron-up",
        native_unit_of_measurement=PERCENTAGE,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=_limit("upper_percent"),
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: RensonConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the sensors."""
    async_add_entities(RensonSensor(entry.runtime_data, desc) for desc in SENSORS)


class RensonSensor(RensonEntity, SensorEntity):
    """A value read from the unit."""

    entity_description: RensonSensorDescription

    @property
    def native_value(self) -> StateType:
        value = self.entity_description.value_fn(self.coordinator.data)
        options = self.entity_description.options
        # A value newer firmware adds would otherwise make the enum sensor fail.
        return None if options and value not in options else value
