"""Config flow to configure AVGear Matrix."""

from __future__ import annotations

import logging
import asyncio

from typing import Any

from hdmimatrix import AsyncHDMIMatrix

import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.core import callback

from .const import DEFAULT_PORT, DOMAIN, POWER_ON_DELAY
from .coordinator import normalize_host

_LOGGER = logging.getLogger(__name__)

DATA_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_HOST): str,
        vol.Required(CONF_PORT, default=DEFAULT_PORT): vol.All(
            int, vol.Range(min=1, max=65535)
        ),
    }
)


async def _validate_connection(host: str, port: int) -> bool:
    matrix = AsyncHDMIMatrix(host, port)

    # Using async context manager
    async with matrix:
        # Power on the device during initial setup
        await matrix.power_on()

        # Give the matrix time to boot, so it answers the name query
        await asyncio.sleep(POWER_ON_DELAY)

        name = await matrix.get_device_name()
        _LOGGER.debug("Device found: %s", name)
        return bool(name)


class AVGearMatrixConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a AVGear Matrix config flow."""

    VERSION = 1

    @callback
    def _async_get_entry(self, data: dict[str, Any]) -> ConfigFlowResult:
        return self.async_create_entry(
            title=f"AVGear Matrix ({data[CONF_HOST]}:{data[CONF_PORT]})",
            data={
                CONF_HOST: data[CONF_HOST],
                CONF_PORT: data[CONF_PORT],
            },
        )

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle a flow initialized by the user."""
        if user_input is None:
            return self.async_show_form(step_id="user", data_schema=DATA_SCHEMA)

        errors = {}

        # A host with surrounding whitespace never connects, so strip it
        # rather than reject a stray space pasted in with the address.
        host = user_input[CONF_HOST].strip()
        port = user_input[CONF_PORT]
        user_input = {**user_input, CONF_HOST: host}

        # Normalise the host the way the device ID does, so one device cannot
        # be added twice under two spellings (e.g. Matrix.local and
        # matrix.local), which would give both entries the same entity IDs.
        # Existing entries are compared the same way, since entries made
        # before this change have the host as typed in their unique ID.
        await self.async_set_unique_id(f"{normalize_host(host)}:{port}")
        self._abort_if_unique_id_configured()
        for entry in self._async_current_entries(include_ignore=False):
            if (
                normalize_host(entry.data[CONF_HOST]) == normalize_host(host)
                and entry.data[CONF_PORT] == port
            ):
                return self.async_abort(reason="already_configured")

        try:
            result = await _validate_connection(host, port)
            if not result:
                errors["base"] = "unsupported_model"
        except (OSError, RuntimeError) as err:
            # hdmimatrix raises RuntimeError when it cannot connect or the
            # connection drops mid-request; OSError covers socket-level failures.
            _LOGGER.debug("Cannot connect to %s:%s: %s", host, port, err)
            errors["base"] = "cannot_connect"

        if errors:
            return self.async_show_form(
                step_id="user", data_schema=DATA_SCHEMA, errors=errors
            )

        return self._async_get_entry(user_input)
