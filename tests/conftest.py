"""Shared fixtures for the AVGear Matrix tests."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncGenerator, Generator
import pathlib
from unittest.mock import PropertyMock, patch

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from homeassistant.core import HomeAssistant, State
from homeassistant.helpers import entity_registry as er

from custom_components.avgear_matrix.const import DOMAIN

pytest_plugins = ["pytest_homeassistant_custom_component"]

CUSTOM_COMPONENTS = pathlib.Path(__file__).resolve().parent.parent / "custom_components"


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    """Enable custom integrations, and make this repo's integration findable.

    pytest-homeassistant-custom-component bundles its own custom_components
    package, which shadows the one in this repo, so add ours to its path.
    """
    import custom_components  # noqa: PLC0415

    if str(CUSTOM_COMPONENTS) not in custom_components.__path__:
        custom_components.__path__.insert(0, str(CUSTOM_COMPONENTS))
    yield


@pytest.fixture(autouse=True)
def no_power_on_delay() -> Generator[None]:
    """Skip the wait after power-on; tests that need it patch it back."""
    with (
        patch("custom_components.avgear_matrix.coordinator.POWER_ON_DELAY", 0),
        patch("custom_components.avgear_matrix.config_flow.POWER_ON_DELAY", 0),
    ):
        yield


@pytest.fixture(autouse=True)
def enable_all_entities(request: pytest.FixtureRequest) -> Generator[None]:
    """Create every entity enabled, including those disabled by default.

    Most tests read every entity's state. Mark a test with
    ``@pytest.mark.default_enabled_entities`` to keep the defaults.
    """
    if request.node.get_closest_marker("default_enabled_entities") is not None:
        yield
        return
    with patch(
        "homeassistant.helpers.entity.Entity.entity_registry_enabled_default",
        new_callable=PropertyMock,
        return_value=True,
    ):
        yield


@pytest.fixture(autouse=True, scope="session")
def mock_bluetooth_adapters() -> Generator[None]:
    """Replace the plugin's Bluetooth fixture with one that does nothing.

    pytest-homeassistant-custom-component runs Home Assistant core's
    Bluetooth fixture for every test session. It patches functions inside the
    Bluetooth libraries, so a release that renames one (habluetooth 10 did)
    makes every test error at setup. This integration does not use
    Bluetooth, so it needs none of those patches.
    """
    yield


class FakeMatrix:
    """A TCP server that speaks the matrix's ASCII protocol.

    Like the real device, it answers nothing but power commands while it is
    powered off, or for boot_time seconds after it is switched on.
    """

    def __init__(
        self,
        powered_on: bool = True,
        device_type: str = "HDBaseT Matrix",
        boot_time: float = 0.0,
        name: str = "TMX44PRO AVK",
        ports: int = 4,
    ) -> None:
        self.powered_on = powered_on
        self.device_type = device_type
        self.name = name
        self.boot_time = boot_time
        self._ready_at = 0.0
        self.commands: list[str] = []
        self.ports = ports
        self.routing = {o: o for o in range(1, ports + 1)}
        self.output_power = dict.fromkeys(range(1, 9), True)
        self.hdbt_power = True
        self.port = 0
        self._server: asyncio.Server | None = None

    async def start(self) -> None:
        """Start serving, on the same port as before if restarted."""
        self._server = await asyncio.start_server(self.handle, "127.0.0.1", self.port)
        self.port = self._server.sockets[0].getsockname()[1]

    async def stop(self) -> None:
        """Stop accepting connections, as if the matrix dropped off the network."""
        assert self._server is not None
        self._server.close()
        await self._server.wait_closed()
        self._server = None

    def reply(self, cmd: str) -> str:
        """Return the device's reply to one command (without its "." ending)."""
        now = asyncio.get_running_loop().time()
        if cmd == "PowerON":
            if not self.powered_on:
                self._ready_at = now + self.boot_time
            self.powered_on = True
            return "PowerON"
        if cmd == "PowerOFF":
            self.powered_on = False
            return "PowerOFF"
        if not self.powered_on or now < self._ready_at:
            return ""
        if cmd == "/*Name":
            return self.name
        if cmd == "/*Type":
            return self.device_type
        if cmd == "/^Version":
            return "V1.02"
        if cmd == "STA_IN":
            numbers = " ".join(str(p) for p in range(1, self.ports + 1))
            links = " ".join("Y" if p == self.ports else "N" for p in range(1, self.ports + 1))
            return f"IN   {numbers}\r\nLINK {links}"
        if cmd == "STA_VIDEO":
            return "\r\n".join(
                f"Output {o:02d} Switch To In {i:02d}!" for o, i in self.routing.items()
            )
        if cmd == "STA_PHDBT":
            return f"PHDBT {'ON' if self.hdbt_power else 'OFF'}!"
        if cmd == "STA_POUT":
            return "\r\n".join(
                f"Turn {'ON' if on else 'OFF'} Output {o}!"
                for o, on in self.output_power.items()
            )
        if cmd in ("PHDBTON", "PHDBTOFF"):
            self.hdbt_power = cmd == "PHDBTON"
            return f"PHDBT {'ON' if self.hdbt_power else 'OFF'}!"
        if cmd[:1] in ("@", "$") and cmd[1:4] == "OUT":
            on = cmd[0] == "@"
            output = int(cmd[4:])
            for o in self.output_power if output == 0 else [output]:
                self.output_power[o] = on
            return f"Turn {'ON' if on else 'OFF'} Output {output:02d}!"
        if cmd.startswith("OUT") and ":" in cmd:
            output, input_ = (int(x) for x in cmd[3:].split(":"))
            self.routing[output] = input_
            return f"Output {output:02d} Switch To In {input_:02d}!"
        return ""

    async def handle(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        """Serve one client connection."""
        buf = ""
        while data := await reader.read(256):
            buf += data.decode()
            while "." in buf:
                cmd, buf = buf.split(".", 1)
                self.commands.append(cmd)
                if response := self.reply(cmd):
                    writer.write((response + "\r\n").encode())
                    await writer.drain()
        writer.close()


@pytest.fixture
async def fake_matrix(
    request: pytest.FixtureRequest, socket_enabled: None
) -> AsyncGenerator[FakeMatrix]:
    """Start a FakeMatrix on a free local port.

    Parametrize indirectly to pass FakeMatrix arguments, e.g.
    ``@pytest.mark.parametrize("fake_matrix", [{"powered_on": False}], indirect=True)``.
    """
    matrix = FakeMatrix(**getattr(request, "param", {}))
    await matrix.start()
    yield matrix
    if matrix._server is not None:
        await matrix.stop()


async def setup_integration(hass: HomeAssistant, port: int) -> MockConfigEntry:
    """Add and set up an entry for a matrix on 127.0.0.1."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={"host": "127.0.0.1", "port": port},
        unique_id=f"127.0.0.1:{port}",
    )
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


def entity_keys(hass: HomeAssistant, entry: MockConfigEntry) -> list[str]:
    """Return each entity's unique ID without the device ID prefix."""
    prefix = f"{entry.runtime_data.device_id}_"
    return sorted(
        e.unique_id.removeprefix(prefix)
        for e in er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
    )


def entity_state(hass: HomeAssistant, entry: MockConfigEntry, key: str) -> State:
    """Return the state of the entity whose unique ID ends in key."""
    unique_id = f"{entry.runtime_data.device_id}_{key}"
    for e in er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id):
        if e.unique_id == unique_id:
            state = hass.states.get(e.entity_id)
            assert state is not None
            return state
    raise AssertionError(f"No entity with unique ID {unique_id}")


ALL_ENTITIES = [
    "device_name",
    "device_type",
    "firmware_version",
    "hdbt_power",
    "lib_version",
    "matrix_output_1",
    "matrix_output_2",
    "matrix_output_3",
    "matrix_output_4",
    "num_inputs",
    "num_outputs",
    "output_1_power",
    "output_2_power",
    "output_3_power",
    "output_4_power",
    "power",
]
