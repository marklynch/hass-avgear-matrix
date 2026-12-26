"""Sensor platform for AVGear Matrix."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from homeassistant.components.sensor import SensorEntity, SensorEntityDescription
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .coordinator import AVGearMatrixConfigEntry, AVGearMatrixDataUpdateCoordinator
from .entity import AVGearMatrixEntity

# The sensors only read the coordinator's data.
PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class AVGearMatrixSensorEntityDescription(SensorEntityDescription):
    """A sensor description with the function that reads its value."""

    value_fn: Callable[[AVGearMatrixDataUpdateCoordinator], str | int | None]
    # Device details are None until loaded: the matrix has been off since
    # startup. The library version is known from the start.
    needs_device_info: bool = True


def _detail(key: str) -> Callable[[AVGearMatrixDataUpdateCoordinator], str | None]:
    """Return a function that reads one of the device details."""
    return lambda coordinator: (coordinator.device_info or {}).get(key)


SENSOR_DESCRIPTIONS = [
    AVGearMatrixSensorEntityDescription(
        key="device_name",
        translation_key="device_name",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=_detail("model"),
    ),
    AVGearMatrixSensorEntityDescription(
        key="device_type",
        translation_key="device_type",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=_detail("type"),
    ),
    # The port counts match the number of output selects and switches, so
    # they are rarely needed.
    AVGearMatrixSensorEntityDescription(
        key="num_inputs",
        translation_key="num_inputs",
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        value_fn=lambda coordinator: coordinator.num_inputs,
    ),
    AVGearMatrixSensorEntityDescription(
        key="num_outputs",
        translation_key="num_outputs",
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        value_fn=lambda coordinator: coordinator.num_outputs,
    ),
    AVGearMatrixSensorEntityDescription(
        key="firmware_version",
        translation_key="firmware_version",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=_detail("version"),
    ),
    # Only useful when reporting a problem.
    AVGearMatrixSensorEntityDescription(
        key="lib_version",
        translation_key="lib_version",
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        value_fn=lambda coordinator: coordinator.lib_version,
        needs_device_info=False,
    ),
]


async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: AVGearMatrixConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the AVGear Sensor platform."""
    coordinator = config_entry.runtime_data
    async_add_entities(
        AvgearMatrixSensor(coordinator, description)
        for description in SENSOR_DESCRIPTIONS
    )


class AvgearMatrixSensor(AVGearMatrixEntity, SensorEntity):
    """Sensor entity for AVGear Matrix device information."""

    entity_description: AVGearMatrixSensorEntityDescription

    def __init__(
        self,
        coordinator: AVGearMatrixDataUpdateCoordinator,
        description: AVGearMatrixSensorEntityDescription,
    ) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator, description, description.key)

    @property
    def native_value(self) -> str | int | None:
        """Return the sensor value."""
        if (
            self.entity_description.needs_device_info
            and self.coordinator.device_info is None
        ):
            return None
        return self.entity_description.value_fn(self.coordinator)
