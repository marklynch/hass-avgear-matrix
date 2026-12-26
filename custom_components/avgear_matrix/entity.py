"""Base entity for AVGear Matrix."""

from __future__ import annotations

from homeassistant.helpers.entity import EntityDescription
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .coordinator import AVGearMatrixDataUpdateCoordinator


class AVGearMatrixEntity(CoordinatorEntity[AVGearMatrixDataUpdateCoordinator]):
    """An entity of the matrix device, named by its translation key.

    The unique ID is the device ID followed by unique_suffix.
    """

    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: AVGearMatrixDataUpdateCoordinator,
        description: EntityDescription,
        unique_suffix: str,
    ) -> None:
        """Initialize the entity."""
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = f"{coordinator.device_id}_{unique_suffix}"
        self._attr_device_info = coordinator.ha_device_info


class AVGearMatrixControlEntity(AVGearMatrixEntity):
    """A control that only works while the matrix is on.

    It is unavailable while the matrix is off, as well as when the last poll
    failed.
    """

    @property
    def available(self) -> bool:
        """Return true if the last poll succeeded and the matrix is on."""
        return super().available and bool(self.coordinator.is_powered_on)
