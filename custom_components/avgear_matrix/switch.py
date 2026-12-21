"""Switch platform for AVGear Matrix."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import (
    SwitchDeviceClass,
    SwitchEntity,
    SwitchEntityDescription,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .coordinator import AVGearMatrixConfigEntry, AVGearMatrixDataUpdateCoordinator
from .entity import AVGearMatrixControlEntity, AVGearMatrixEntity

# Actions wait for the coordinator's lock, which already sends one command
# to the matrix at a time.
PARALLEL_UPDATES = 0

POWER_SWITCH_DESCRIPTION = SwitchEntityDescription(
    key="power",
    translation_key="power",
    device_class=SwitchDeviceClass.SWITCH,
)

HDBT_POWER_SWITCH_DESCRIPTION = SwitchEntityDescription(
    key="hdbt_power",
    translation_key="hdbt_power",
    device_class=SwitchDeviceClass.SWITCH,
)

OUTPUT_POWER_SWITCH_DESCRIPTION = SwitchEntityDescription(
    key="output_power",
    translation_key="output_power",
    device_class=SwitchDeviceClass.SWITCH,
)


async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: AVGearMatrixConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the AVGear Switch platform."""
    coordinator = config_entry.runtime_data

    # The power switch is always needed, including to switch on a matrix
    # that was off when Home Assistant started.
    async_add_entities([AvgearMatrixPowerSwitch(coordinator)])

    @callback
    def _add_device_entities() -> None:
        # The device type and number of outputs are only known once the
        # device details load.
        device_type = (coordinator.device_info or {}).get("type", "")
        entities: list[SwitchEntity] = []
        if "HDBaseT" in device_type:
            entities.append(AvgearMatrixHdbtPowerSwitch(coordinator))
        for output_num in range(1, coordinator.num_outputs + 1):
            entities.append(AvgearMatrixOutputSwitch(coordinator, output_num))
        async_add_entities(entities)

    coordinator.async_when_device_info_loaded(_add_device_entities)


class AvgearMatrixPowerSwitch(AVGearMatrixEntity, SwitchEntity):
    """Switch entity for matrix power state.

    Available whenever the last poll succeeded, so a matrix that is off can
    be switched on.
    """

    def __init__(self, coordinator: AVGearMatrixDataUpdateCoordinator) -> None:
        """Initialize the switch."""
        super().__init__(
            coordinator, POWER_SWITCH_DESCRIPTION, POWER_SWITCH_DESCRIPTION.key
        )

    @property
    def is_on(self) -> bool | None:
        """Return true if the matrix is powered on."""
        return self.coordinator.is_powered_on

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn the matrix on."""
        await self.coordinator.async_power_on()
        await self._async_show_change()

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn the matrix off."""
        await self.coordinator.async_power_off()
        await self._async_show_change()

    async def _async_show_change(self) -> None:
        # Show the new state now: a refresh requested within 10 seconds of
        # the last one is delayed. Notify every entity, since power also
        # decides whether the other controls are available.
        self.coordinator.async_update_listeners()
        await self.coordinator.async_request_refresh()


class AvgearMatrixHdbtPowerSwitch(AVGearMatrixControlEntity, SwitchEntity):
    """Switch entity for HdBT power state."""

    def __init__(self, coordinator: AVGearMatrixDataUpdateCoordinator) -> None:
        """Initialize the switch."""
        super().__init__(
            coordinator, HDBT_POWER_SWITCH_DESCRIPTION, HDBT_POWER_SWITCH_DESCRIPTION.key
        )

    @property
    def is_on(self) -> bool | None:
        """Return true if HdBT is powered on."""
        return self.coordinator.is_hdbt_powered_on

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn HdBT on."""
        await self.coordinator.async_hdbt_power_on()
        await self._async_show_change()

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn HdBT off."""
        await self.coordinator.async_hdbt_power_off()
        await self._async_show_change()

    async def _async_show_change(self) -> None:
        # Show the new state now: a refresh requested within 10 seconds of
        # the last one is delayed.
        self.coordinator.async_update_listeners()
        await self.coordinator.async_request_refresh()


class AvgearMatrixOutputSwitch(AVGearMatrixControlEntity, SwitchEntity):
    """Switch entity for an individual output power state."""

    def __init__(
        self, coordinator: AVGearMatrixDataUpdateCoordinator, output_num: int
    ) -> None:
        """Initialize the switch."""
        super().__init__(
            coordinator, OUTPUT_POWER_SWITCH_DESCRIPTION, f"output_{output_num}_power"
        )
        self.output_num = output_num
        self._attr_translation_placeholders = {"number": str(output_num)}

    @property
    def is_on(self) -> bool | None:
        """Return true if this output is powered on."""
        return self.coordinator.output_power_status.get(self.output_num)

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn this output on."""
        await self.coordinator.async_output_on(self.output_num)
        self.async_write_ha_state()
        await self.coordinator.async_request_refresh()

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn this output off."""
        await self.coordinator.async_output_off(self.output_num)
        self.async_write_ha_state()
        await self.coordinator.async_request_refresh()
