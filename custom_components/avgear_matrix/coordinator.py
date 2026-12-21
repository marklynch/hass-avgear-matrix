"""DataUpdateCoordinator for AVGear Matrix integration."""

from __future__ import annotations

import asyncio
import hashlib
import ipaddress
import logging
from collections.abc import AsyncIterator, Awaitable, Callable, Mapping
from contextlib import asynccontextmanager
from typing import Any

_CROCKFORD_ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"


def _crockford32_encode(n: int) -> str:
    """Encode an integer as a Crockford Base32 string."""
    if n == 0:
        return "0"
    result = []
    while n:
        result.append(_CROCKFORD_ALPHABET[n & 31])
        n >>= 5
    return "".join(reversed(result))


def normalize_host(host: str) -> str:
    """Return the one canonical spelling of a host, so one device is one host.

    Surrounding whitespace is removed. An IP address is reduced to its
    canonical form (IPv6 can be written several ways), and a hostname is
    lowercased, since DNS names are case-insensitive.

    Changing this changes every device ID built from it, and so every entity
    ID. tests/test_device_id.py pins known values to catch that.
    """
    host = host.strip()
    try:
        return ipaddress.ip_address(host).compressed
    except ValueError:
        return host.lower()


def configuration_url(host: str) -> str:
    """Return the URL of the matrix's web page, bracketing an IPv6 address."""
    try:
        if ipaddress.ip_address(host).version == 6:
            return f"http://[{host}]"
    except ValueError:
        pass  # A hostname
    return f"http://{host}"


def device_short_id(data: Mapping[str, Any]) -> str:
    """Return the short device ID of a config entry, from its data.

    A reconfigured entry stores the ID it had before, so a new host or port
    keeps the device and its entities. Otherwise it comes from the host and
    port.
    """
    return data.get(CONF_SHORT_ID) or _short_device_id(data[CONF_HOST], data[CONF_PORT])


def _short_device_id(host: str, port: int) -> str:
    """Build a short, stable identifier for a device from its host and port.

    The ID is always 8 Crockford Base32 characters: the first 40 bits of a
    SHA-256 hash of ``host:port``, with the host normalised first.
    """
    digest = hashlib.sha256(f"{normalize_host(host)}:{port}".encode()).digest()
    return _crockford32_encode(int.from_bytes(digest[:5], "big")).zfill(8)

from hdmimatrix import AsyncHDMIMatrix

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_PORT, MAX_LENGTH_STATE_STATE
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import (
    CONF_SHORT_ID,
    DEVICE_NAME,
    DOMAIN,
    MANUFACTURER,
    POWER_ON_DELAY,
    SCAN_INTERVAL,
    UNKNOWN,
)

_LOGGER = logging.getLogger(__name__)


type AVGearMatrixConfigEntry = ConfigEntry[AVGearMatrixDataUpdateCoordinator]


class AVGearMatrixDataUpdateCoordinator(DataUpdateCoordinator[dict[int, int]]):
    """Class to manage fetching AVGear data."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: AVGearMatrixConfigEntry,
        matrix: AsyncHDMIMatrix,
        host: str,
    ) -> None:
        """Initialize global AVGear data updater."""
        self.matrix = matrix

        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=SCAN_INTERVAL,
        )

        self.host = host
        self.short_id = device_short_id(entry.data)
        self.device_id = f"avgear_matrix_{self.short_id}"
        # Static device details (name, type, firmware). Loaded on the first
        # poll that finds the matrix powered on, since it does not answer
        # these queries while off. None until then.
        self.device_info: dict[str, str] | None = None
        self.lib_version: str | None = None
        self.num_inputs: int = 4
        self.num_outputs: int = 4
        self.is_powered_on: bool | None = None
        self.is_hdbt_powered_on: bool | None = None
        self.output_power_status: dict[int, bool] = {}
        self._lock = asyncio.Lock()

    async def _async_update_data(self) -> dict[int, int]:
        """Fetch data from AVGear Matrix."""
        try:
            async with self._lock, self.matrix:
                self.is_powered_on = await self.matrix.is_powered_on()
                if not self.is_powered_on:
                    # A powered-off matrix answers nothing but power commands,
                    # and each unanswered query waits for the read timeout, so
                    # skip the rest and keep the last known state.
                    _LOGGER.debug("Poll: matrix is powered off")
                    return self.data or {}
                if self.device_info is None:
                    await self._async_load_device_info()
                video_status = await self.matrix.get_video_status_parsed()
                self.is_hdbt_powered_on = await self.matrix.is_hdbt_powered_on()
                self.output_power_status = await self.matrix.get_output_power_status_parsed()
                _LOGGER.debug(
                    "Poll: video=%s powered=%s hdbt=%s outputs=%s",
                    video_status,
                    self.is_powered_on,
                    self.is_hdbt_powered_on,
                    self.output_power_status,
                )
                return video_status
        except (OSError, RuntimeError) as error:
            # hdmimatrix raises RuntimeError when it cannot connect or the
            # connection drops mid-request; OSError covers socket-level failures.
            # At setup, Home Assistant turns this into ConfigEntryNotReady with
            # the same message.
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="update_failed",
                translation_placeholders={"error": str(error)},
            ) from error

    @asynccontextmanager
    async def _async_action(
        self, translation_key: str, **placeholders: str
    ) -> AsyncIterator[None]:
        """Hold the lock and the connection open for one action.

        A connection failure raises HomeAssistantError with the message named
        by translation_key, so the user sees that the action failed.
        """
        try:
            async with self._lock, self.matrix:
                yield
        except (OSError, RuntimeError) as err:
            # hdmimatrix raises HDMIMatrixConnectionError (both) when it
            # cannot connect or the connection drops mid-request.
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key=translation_key,
                translation_placeholders={**placeholders, "error": str(err)},
            ) from err

    @staticmethod
    def _require_reply(reply: str) -> None:
        """Fail the action if the matrix did not answer the command.

        hdmimatrix returns an empty reply when the read times out, e.g. when
        the matrix is off and ignores the command. TimeoutError is an OSError,
        so _async_action reports it like a connection failure.
        """
        if not reply:
            raise TimeoutError("the matrix did not reply")

    async def async_power_on(self) -> None:
        """Power on the matrix."""
        async with self._async_action("power_on_failed"):
            was_on = self.is_powered_on
            reply = await self.matrix.power_on()
            _LOGGER.debug("Power on reply: %s", reply)
            self._require_reply(reply)
            self.is_powered_on = True
            if not was_on:
                # Give the matrix time to boot before anything queries it.
                # Holding the lock keeps polls waiting meanwhile.
                await asyncio.sleep(POWER_ON_DELAY)

    async def async_power_off(self) -> None:
        """Power off the matrix."""
        async with self._async_action("power_off_failed"):
            reply = await self.matrix.power_off()
            _LOGGER.debug("Power off reply: %s", reply)
            self._require_reply(reply)
            self.is_powered_on = False

    async def async_hdbt_power_on(self) -> None:
        """Power on HdBT."""
        async with self._async_action("hdbt_power_on_failed"):
            reply = await self.matrix.hdbt_power_on()
            _LOGGER.debug("HdBT power on reply: %s", reply)
            self._require_reply(reply)
            self.is_hdbt_powered_on = True

    async def async_hdbt_power_off(self) -> None:
        """Power off HdBT."""
        async with self._async_action("hdbt_power_off_failed"):
            reply = await self.matrix.hdbt_power_off()
            _LOGGER.debug("HdBT power off reply: %s", reply)
            self._require_reply(reply)
            self.is_hdbt_powered_on = False

    async def async_output_on(self, output_num: int) -> None:
        """Power on an individual output."""
        output = str(output_num)
        async with self._async_action("output_on_failed", output=output):
            reply = await self.matrix.output_on(output_num)
            _LOGGER.debug("Output %s on reply: %s", output_num, reply)
            self._require_reply(reply)
            self.output_power_status[output_num] = await self.matrix.is_output_on(output_num)

    async def async_output_off(self, output_num: int) -> None:
        """Power off an individual output."""
        output = str(output_num)
        async with self._async_action("output_off_failed", output=output):
            reply = await self.matrix.output_off(output_num)
            _LOGGER.debug("Output %s off reply: %s", output_num, reply)
            self._require_reply(reply)
            self.output_power_status[output_num] = await self.matrix.is_output_on(output_num)

    async def async_route_input_to_output(self, input_num: int, output_num: int) -> None:
        """Route input to output.

        Powers the output on first, so routing to an output the user switched
        off also switches it back on. Its power state is updated to match.
        """
        placeholders = {"input": str(input_num), "output": str(output_num)}
        async with self._async_action("route_failed", **placeholders):
            # A reply confirms the output is on; querying it would delay the route.
            if await self.matrix.output_on(output_num):
                self.output_power_status[output_num] = True
            reply = await self.matrix.route_input_to_output(input_num, output_num)
            _LOGGER.debug("Routed input %s to output %s: %s", input_num, output_num, reply)
            self._require_reply(reply)
            # Update internal state immediately
            self.update_output_state(output_num, input_num)

    async def _async_load_device_info(self) -> None:
        """Load static device details from the matrix.

        Must be called with the lock held and the connection open. If the
        matrix gives no name, device_info stays None and the next poll tries
        again. (Rare: is_powered_on() is itself a name query, so the poll
        only gets here when the matrix has just given a name.)

        Connection errors propagate, to fail the poll. Any other error, such
        as a reply the library cannot parse, is logged and the detail it was
        for falls back to a placeholder, so it cannot stop every poll.
        """
        # Ask for the name first: if the matrix gives none, it is not ready,
        # and the other queries would each wait for the read timeout too.
        name = await self._async_query_detail("name", self.matrix.get_device_name)
        if not name:
            _LOGGER.debug("Device info not available yet; will retry next poll")
            return

        device_type = await self._async_query_detail("type", self.matrix.get_device_type)
        version = await self._async_query_detail("version", self.matrix.get_device_version)
        input_status = await self._async_query_detail(
            "input status", self.matrix.get_input_status_parsed
        )
        # Set the port counts before device_info, which signals that
        # entities depending on them can be created.
        if input_status:
            self.num_inputs = len(input_status)
            self.num_outputs = len(input_status)
        # The details become sensor states, which Home Assistant limits to
        # 255 characters, so a long reply cannot break the sensors.
        self.device_info = {
            "model": name[:MAX_LENGTH_STATE_STATE],
            "type": (device_type or UNKNOWN)[:MAX_LENGTH_STATE_STATE],
            "version": (version or UNKNOWN)[:MAX_LENGTH_STATE_STATE],
        }
        _LOGGER.debug(
            "Device info: %s (%s inputs, %s outputs)",
            self.device_info,
            self.num_inputs,
            self.num_outputs,
        )

    async def _async_query_detail(
        self, label: str, query: Callable[[], Awaitable[Any]]
    ) -> Any:
        """Run one device-detail query, returning None if it fails.

        Connection errors propagate, to fail the poll.
        """
        try:
            return await query()
        except (OSError, RuntimeError):
            raise
        except Exception:  # noqa: BLE001
            _LOGGER.warning("Could not read the device %s", label, exc_info=True)
            return None

    @callback
    def async_when_device_info_loaded(self, action: Callable[[], None]) -> None:
        """Run action once the device details are loaded.

        Runs it now if they already are. Otherwise runs it after the first
        poll that loads them, e.g. once the matrix is switched on, if it was
        off when Home Assistant started.
        """
        if self.device_info is not None:
            action()
            return

        done = False

        @callback
        def _check() -> None:
            nonlocal done
            if done or self.device_info is None:
                return
            done = True
            action()

        assert self.config_entry is not None
        self.config_entry.async_on_unload(self.async_add_listener(_check))

    @property
    def ha_device_info(self) -> DeviceInfo:
        """Return HA DeviceInfo for this device."""
        info = self.device_info or {}
        return DeviceInfo(
            identifiers={(DOMAIN, self.device_id)},
            manufacturer=MANUFACTURER,
            name=f"{DEVICE_NAME} {self.short_id}",
            model=info.get("model"),
            configuration_url=configuration_url(self.host),
        )

    def update_output_state(self, output_num: int, input_num: int) -> None:
        """Update the internal state for a specific output immediately."""
        if self.data is None:
            self.data = {}
        self.data[output_num] = input_num
        _LOGGER.debug(
            "Updated internal state: output %s -> input %s", output_num, input_num
        )
