"""Select platform for AVGear Matrix."""

from homeassistant.components.select import SelectEntity, SelectEntityDescription
from homeassistant.config_entries import ConfigEntry

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity


SELECT_DESCRIPTION = SelectEntityDescription(
    key="matrix_output",
)


async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: ConfigEntry,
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


class AvgearMatrixSelect(CoordinatorEntity, SelectEntity):
    """Select entity for matrix output."""

    def __init__(
        self, coordinator, description: SelectEntityDescription, output_num
    ) -> None:
        """Set up the AVGear Select platform."""
        super().__init__(coordinator)
        self.entity_description = description

        self.output_num = output_num
        self._attr_unique_id = f"{coordinator.device_id}_{description.key}_{output_num}"
        self._attr_has_entity_name = True
        self._attr_translation_key = "matrix_output"
        self._attr_translation_placeholders = {"number": str(output_num)}

        self._attr_options = [str(i) for i in range(1, coordinator.num_inputs + 1)]

        self._attr_device_info = coordinator.ha_device_info

    @property
    def available(self) -> bool:
        """Return true if the last poll succeeded and the matrix is on."""
        return super().available and bool(self.coordinator.is_powered_on)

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
