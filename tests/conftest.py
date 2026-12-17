"""Shared fixtures for the AVGear Matrix tests."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncGenerator
import pathlib

import pytest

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


class FakeMatrix:
    """A TCP server that speaks the matrix's ASCII protocol.

    Like the real device, it answers nothing but power commands while it is
    powered off.
    """

    def __init__(
        self, powered_on: bool = True, device_type: str = "HDBaseT Matrix"
    ) -> None:
        self.powered_on = powered_on
        self.device_type = device_type
        self.commands: list[str] = []
        self.routing = {1: 1, 2: 2, 3: 3, 4: 4}
        self.port = 0

    def reply(self, cmd: str) -> str:
        """Return the device's reply to one command (without its "." ending)."""
        if cmd == "PowerON":
            self.powered_on = True
            return "PowerON"
        if cmd == "PowerOFF":
            self.powered_on = False
            return "PowerOFF"
        if not self.powered_on:
            return ""
        if cmd == "/*Name":
            return "TMX44PRO AVK"
        if cmd == "/*Type":
            return self.device_type
        if cmd == "/^Version":
            return "V1.02"
        if cmd == "STA_IN":
            return "IN   1 2 3 4\r\nLINK N N N Y"
        if cmd == "STA_VIDEO":
            return "\r\n".join(
                f"Output {o:02d} Switch To In {i:02d}!" for o, i in self.routing.items()
            )
        if cmd == "STA_PHDBT":
            return "PHDBT ON!"
        if cmd == "STA_POUT":
            return "\r\n".join(f"Turn ON Output {o}!" for o in range(1, 9))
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
    server = await asyncio.start_server(matrix.handle, "127.0.0.1", 0)
    matrix.port = server.sockets[0].getsockname()[1]
    yield matrix
    server.close()
    await server.wait_closed()
