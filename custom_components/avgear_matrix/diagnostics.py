"""Diagnostics support for AVGear Matrix."""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import REDACTED, async_redact_data
from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant

from .coordinator import AVGearMatrixConfigEntry

# The host can be a public address or a name that identifies the network.
TO_REDACT = {CONF_HOST}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: AVGearMatrixConfigEntry
) -> dict[str, Any]:
    """Return diagnostics for a config entry."""
    coordinator = entry.runtime_data
    # The entry title and connection errors name the host too, so the
    # title is left out and the host taken out of the error.
    last_exception = None
    if coordinator.last_exception is not None:
        last_exception = repr(coordinator.last_exception).replace(
            entry.data[CONF_HOST], REDACTED
        )
    return {
        "entry_data": async_redact_data(dict(entry.data), TO_REDACT),
        "library_version": coordinator.lib_version,
        "device_id": coordinator.device_id,
        "last_update_success": coordinator.last_update_success,
        "last_exception": last_exception,
        "device_info": coordinator.device_info,
        "num_inputs": coordinator.num_inputs,
        "num_outputs": coordinator.num_outputs,
        "is_powered_on": coordinator.is_powered_on,
        "is_hdbt_powered_on": coordinator.is_hdbt_powered_on,
        "output_power": coordinator.output_power_status,
        "routing": coordinator.data,
    }
