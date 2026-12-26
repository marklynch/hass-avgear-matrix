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

from .const import CONF_SHORT_ID, DEFAULT_PORT, DOMAIN, POWER_ON_DELAY
from .coordinator import device_short_id, normalize_host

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


def _title(host: str, port: int) -> str:
    """Return the default title of an entry."""
    return f"AVGear Matrix ({host}:{port})"


class AVGearMatrixConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a AVGear Matrix config flow."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle a flow initialized by the user."""
        if user_input is None:
            return self.async_show_form(step_id="user", data_schema=DATA_SCHEMA)

        # A host with surrounding whitespace never connects, so strip it
        # rather than reject a stray space pasted in with the address.
        host = user_input[CONF_HOST].strip()
        port = user_input[CONF_PORT]

        # Normalise the host the way the device ID does, so one device cannot
        # be added twice under two spellings (e.g. Matrix.local and
        # matrix.local), which would give both entries the same entity IDs.
        await self.async_set_unique_id(f"{normalize_host(host)}:{port}")
        self._abort_if_unique_id_configured()
        if self._is_configured(host, port):
            return self.async_abort(reason="already_configured")

        if errors := await self._async_check_device(host, port):
            return self.async_show_form(
                step_id="user", data_schema=DATA_SCHEMA, errors=errors
            )

        return self.async_create_entry(
            title=_title(host, port), data={CONF_HOST: host, CONF_PORT: port}
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Change the host or port of a matrix, e.g. after its address changes.

        The entry keeps its device ID, so the device and its entities stay
        the same.
        """
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}

        if user_input is not None:
            host = user_input[CONF_HOST].strip()
            port = user_input[CONF_PORT]
            if self._is_configured(host, port, ignore_entry_id=entry.entry_id):
                return self.async_abort(reason="already_configured")
            errors = await self._async_check_device(host, port)
            if not errors:
                # Keep a title the user chose; update the one made at setup.
                old_title = _title(entry.data[CONF_HOST], entry.data[CONF_PORT])
                return self.async_update_reload_and_abort(
                    entry,
                    unique_id=f"{normalize_host(host)}:{port}",
                    title=_title(host, port) if entry.title == old_title else entry.title,
                    data_updates={
                        CONF_HOST: host,
                        CONF_PORT: port,
                        CONF_SHORT_ID: device_short_id(entry.data),
                    },
                )

        return self.async_show_form(
            step_id="reconfigure",
            data_schema=self.add_suggested_values_to_schema(
                DATA_SCHEMA, user_input or entry.data
            ),
            errors=errors,
        )

    @callback
    def _is_configured(
        self, host: str, port: int, ignore_entry_id: str | None = None
    ) -> bool:
        """Return true if another entry is for this host and port.

        Hosts are compared normalised, since entries made before hosts were
        normalised have the host as typed in their unique ID.
        """
        return any(
            normalize_host(entry.data[CONF_HOST]) == normalize_host(host)
            and entry.data[CONF_PORT] == port
            for entry in self._async_current_entries(include_ignore=False)
            if entry.entry_id != ignore_entry_id
        )

    @staticmethod
    async def _async_check_device(host: str, port: int) -> dict[str, str]:
        """Check that a supported matrix answers, returning any form errors."""
        try:
            if not await _validate_connection(host, port):
                return {"base": "unsupported_model"}
        except (OSError, RuntimeError) as err:
            # hdmimatrix raises RuntimeError when it cannot connect or the
            # connection drops mid-request; OSError covers socket-level failures.
            _LOGGER.debug("Cannot connect to %s:%s: %s", host, port, err)
            return {"base": "cannot_connect"}
        return {}
