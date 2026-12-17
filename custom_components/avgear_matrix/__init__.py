"""The AVGear Matrix integration."""

from importlib.metadata import version as pkg_version

from hdmimatrix import AsyncHDMIMatrix

from homeassistant.const import CONF_HOST, CONF_PORT, Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntry
import logging
from .const import DOMAIN
from .coordinator import AVGearMatrixConfigEntry, AVGearMatrixDataUpdateCoordinator

PLATFORMS = [Platform.SELECT, Platform.SENSOR, Platform.SWITCH]

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant, entry: AVGearMatrixConfigEntry
) -> bool:
    """Set up AVGear Matrix from a config entry."""

    host = entry.data[CONF_HOST]
    port = entry.data[CONF_PORT]
    _LOGGER.debug("Setup Entry %s %s", host, port)

    matrix = AsyncHDMIMatrix(
        host,
        port,
    )

    # The matrix is deliberately not powered on here: setup runs on every
    # Home Assistant start and integration reload, and powering it on would
    # undo a user's choice to switch it off. If it is off, its controls show
    # as unavailable, and the device details are loaded once it is switched on.
    coordinator = AVGearMatrixDataUpdateCoordinator(hass, entry, matrix, host, port)
    coordinator.lib_version = await hass.async_add_executor_job(
        pkg_version, "hdmimatrix"
    )

    # Raises ConfigEntryNotReady if the matrix cannot be reached, so Home
    # Assistant retries setup later.
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    return True


async def async_unload_entry(
    hass: HomeAssistant, entry: AVGearMatrixConfigEntry
) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_config_entry_device(
    hass: HomeAssistant,
    config_entry: AVGearMatrixConfigEntry,
    device_entry: DeviceEntry,
) -> bool:
    """Remove a config entry from a device."""
    # TODO fix unloading device for AVGear
    # Are there any checks that should be run?
    return True
