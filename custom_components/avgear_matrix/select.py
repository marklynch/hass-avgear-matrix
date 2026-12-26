"""Select platform for AVGear Matrix."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity, SelectEntityDescription
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .coordinator import AVGearMatrixConfigEntry, AVGearMatrixDataUpdateCoordinator
from .entity import AVGearMatrixControlEntity

# Actions wait for the coordinator's lock, which already sends one command
# to the matrix at a time.
PARALLEL_UPDATES = 0

SELECT_DESCRIPTION = SelectEntityDescription(
    key="matrix_output",
    translation_key="matrix_output",
)


async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: AVGearMatrixConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the AVGear Select platform."""
    coordinator = config_entry.runtime_data

    @callback
    def _add_entities() -> None:
        # The number of outputs is only known once the device details load.
        async_add_entities(
            AvgearMatrixSelect(coordinator, SELECT_DESCRIPTION, output_num)
            for output_num in range(1, coordinator.num_outputs + 1)
        )

    coordinator.async_when_device_info_loaded(_add_entities)


class AvgearMatrixSelect(AVGearMatrixControlEntity, SelectEntity):
    """Select entity for matrix output."""

    def __init__(
        self,
        coordinator: AVGearMatrixDataUpdateCoordinator,
        description: SelectEntityDescription,
        output_num: int,
    ) -> None:
        """Initialize the select."""
        super().__init__(coordinator, description, f"{description.key}_{output_num}")
        self.output_num = output_num
        self._attr_translation_placeholders = {"number": str(output_num)}
        self._attr_options = [str(i) for i in range(1, coordinator.num_inputs + 1)]

    @property
    def current_option(self) -> str | None:
        """Return the current input for this output, or None if unknown."""
        current_input = self.coordinator.data.get(self.output_num)
        return str(current_input) if current_input else None

    async def async_select_option(self, option: str) -> None:
        """Change the input for this output."""
        await self.coordinator.async_route_input_to_output(int(option), self.output_num)
        # Update every entity, not just this one: routing also powers the
        # output on, which its switch shows.
        self.coordinator.async_update_listeners()
