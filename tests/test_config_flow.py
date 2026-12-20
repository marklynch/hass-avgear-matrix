"""Tests for the AVGear Matrix config flow."""

from __future__ import annotations

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from homeassistant.config_entries import SOURCE_USER
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType, InvalidData

from custom_components.avgear_matrix.const import DOMAIN

from .conftest import FakeMatrix


async def _start_flow(hass: HomeAssistant) -> str:
    """Open the user step and return the flow ID."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"
    assert not result["errors"]
    return result["flow_id"]


async def test_reachable_matrix_creates_entry(
    hass: HomeAssistant, fake_matrix: FakeMatrix
) -> None:
    """A reachable matrix creates an entry with the host and port."""
    flow_id = await _start_flow(hass)

    result = await hass.config_entries.flow.async_configure(
        flow_id, {"host": "127.0.0.1", "port": fake_matrix.port}
    )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == f"AVGear Matrix (127.0.0.1:{fake_matrix.port})"
    assert result["data"] == {"host": "127.0.0.1", "port": fake_matrix.port}
    assert result["result"].unique_id == f"127.0.0.1:{fake_matrix.port}"
    # Adding the device is the one time the matrix is switched on.
    assert "PowerON" in fake_matrix.commands


async def test_host_whitespace_is_stripped(
    hass: HomeAssistant, fake_matrix: FakeMatrix
) -> None:
    """A stray space around the host is removed before connecting and saving."""
    flow_id = await _start_flow(hass)

    result = await hass.config_entries.flow.async_configure(
        flow_id, {"host": " 127.0.0.1 ", "port": fake_matrix.port}
    )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {"host": "127.0.0.1", "port": fake_matrix.port}
    assert result["title"] == f"AVGear Matrix (127.0.0.1:{fake_matrix.port})"


async def test_unreachable_host_shows_cannot_connect(
    hass: HomeAssistant, socket_enabled: None
) -> None:
    """An unreachable host shows cannot_connect and creates nothing."""
    flow_id = await _start_flow(hass)

    result = await hass.config_entries.flow.async_configure(
        flow_id, {"host": "127.0.0.1", "port": 1}  # nothing listens on port 1
    )

    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "cannot_connect"}
    assert not hass.config_entries.async_entries(DOMAIN)


@pytest.mark.parametrize("port", [0, 65536])
async def test_port_out_of_range_is_refused(hass: HomeAssistant, port: int) -> None:
    """A port outside 1-65535 is refused before anything connects."""
    flow_id = await _start_flow(hass)

    with pytest.raises(InvalidData):
        await hass.config_entries.flow.async_configure(
            flow_id, {"host": "127.0.0.1", "port": port}
        )

    assert not hass.config_entries.async_entries(DOMAIN)


@pytest.mark.parametrize("fake_matrix", [{"name": ""}], indirect=True)
async def test_no_device_name_shows_unsupported_model(
    hass: HomeAssistant, fake_matrix: FakeMatrix
) -> None:
    """A device that gives no name after power-on shows unsupported_model."""
    flow_id = await _start_flow(hass)

    result = await hass.config_entries.flow.async_configure(
        flow_id, {"host": "127.0.0.1", "port": fake_matrix.port}
    )

    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "unsupported_model"}
    assert not hass.config_entries.async_entries(DOMAIN)


async def test_recovers_after_error(
    hass: HomeAssistant, fake_matrix: FakeMatrix
) -> None:
    """After an error, sending the form again with a working host succeeds."""
    flow_id = await _start_flow(hass)

    result = await hass.config_entries.flow.async_configure(
        flow_id, {"host": "127.0.0.1", "port": 1}
    )
    assert result["errors"] == {"base": "cannot_connect"}

    result = await hass.config_entries.flow.async_configure(
        flow_id, {"host": "127.0.0.1", "port": fake_matrix.port}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {"host": "127.0.0.1", "port": fake_matrix.port}


@pytest.mark.parametrize(
    ("existing_host", "existing_unique_id", "new_host"),
    [
        # An entry made before hosts were normalised keeps the host as typed.
        ("Matrix.local", "Matrix.local:4001", "matrix.local"),
        ("matrix.local", "matrix.local:4001", "MATRIX.LOCAL"),
        ("::1", "::1:4001", "0:0:0:0:0:0:0:1"),
    ],
)
async def test_same_device_other_spelling_aborts(
    hass: HomeAssistant, existing_host: str, existing_unique_id: str, new_host: str
) -> None:
    """A device already added under another spelling of its host is refused."""
    MockConfigEntry(
        domain=DOMAIN,
        data={"host": existing_host, "port": 4001},
        unique_id=existing_unique_id,
    ).add_to_hass(hass)

    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": SOURCE_USER},
        data={"host": new_host, "port": 4001},
    )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
