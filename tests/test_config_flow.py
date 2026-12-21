"""Tests for the AVGear Matrix config flow."""

from __future__ import annotations

from collections.abc import AsyncGenerator

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from homeassistant.config_entries import SOURCE_USER, ConfigEntryState, ConfigFlowResult
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType, InvalidData
from homeassistant.helpers import entity_registry as er

from custom_components.avgear_matrix.const import DOMAIN

from .conftest import FakeMatrix, setup_integration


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



@pytest.fixture
async def other_matrix() -> AsyncGenerator[FakeMatrix]:
    """A second matrix, on another port: the one an entry is moved to."""
    matrix = FakeMatrix()
    await matrix.start()
    yield matrix
    if matrix._server is not None:
        await matrix.stop()


async def _reconfigure(
    hass: HomeAssistant, entry: MockConfigEntry, host: str, port: int
) -> ConfigFlowResult:
    """Run the reconfigure step with a host and port."""
    result = await entry.start_reconfigure_flow(hass)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "reconfigure"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"host": host, "port": port}
    )
    await hass.async_block_till_done()
    return result


def _entity_ids(hass: HomeAssistant, entry: MockConfigEntry) -> set[str]:
    return {
        e.entity_id
        for e in er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
    }


async def test_reconfigure_keeps_device_and_entities(
    hass: HomeAssistant, fake_matrix: FakeMatrix, other_matrix: FakeMatrix
) -> None:
    """A new address keeps the device ID, so the device and its entities stay."""
    entry = await setup_integration(hass, fake_matrix.port)
    # The title setup gives an entry, which reconfigure updates.
    hass.config_entries.async_update_entry(
        entry, title=f"AVGear Matrix (127.0.0.1:{fake_matrix.port})"
    )
    device_id = entry.runtime_data.device_id
    entity_ids = _entity_ids(hass, entry)

    result = await _reconfigure(hass, entry, " 127.0.0.1 ", other_matrix.port)

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert entry.data["host"] == "127.0.0.1"
    assert entry.data["port"] == other_matrix.port
    assert entry.unique_id == f"127.0.0.1:{other_matrix.port}"
    assert entry.title == f"AVGear Matrix (127.0.0.1:{other_matrix.port})"
    # Reloaded and polling the new matrix, under the old device ID.
    assert entry.state is ConfigEntryState.LOADED
    assert "PowerON" in other_matrix.commands
    other_matrix.commands.clear()
    await entry.runtime_data.async_refresh()
    assert other_matrix.commands
    assert entry.runtime_data.device_id == device_id
    assert _entity_ids(hass, entry) == entity_ids


async def test_reconfigure_twice_keeps_first_device_id(
    hass: HomeAssistant, fake_matrix: FakeMatrix, other_matrix: FakeMatrix
) -> None:
    """A second reconfigure keeps the ID from before the first."""
    entry = await setup_integration(hass, fake_matrix.port)
    device_id = entry.runtime_data.device_id

    for port in (other_matrix.port, fake_matrix.port):
        result = await _reconfigure(hass, entry, "127.0.0.1", port)
        assert result["reason"] == "reconfigure_successful"

    assert entry.runtime_data.device_id == device_id


async def test_reconfigure_keeps_a_chosen_title(
    hass: HomeAssistant, fake_matrix: FakeMatrix, other_matrix: FakeMatrix
) -> None:
    """A title the user gave the entry is not replaced."""
    entry = await setup_integration(hass, fake_matrix.port)
    hass.config_entries.async_update_entry(entry, title="Lounge matrix")

    result = await _reconfigure(hass, entry, "127.0.0.1", other_matrix.port)

    assert result["reason"] == "reconfigure_successful"
    assert entry.title == "Lounge matrix"


async def test_reconfigure_unreachable_shows_error(
    hass: HomeAssistant, fake_matrix: FakeMatrix, other_matrix: FakeMatrix
) -> None:
    """An address that does not answer is refused, and the entry is unchanged."""
    entry = await setup_integration(hass, fake_matrix.port)
    await other_matrix.stop()

    result = await _reconfigure(hass, entry, "127.0.0.1", other_matrix.port)

    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "cannot_connect"}
    assert entry.data == {"host": "127.0.0.1", "port": fake_matrix.port}

    await other_matrix.start()
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"host": "127.0.0.1", "port": other_matrix.port}
    )
    await hass.async_block_till_done()
    assert result["reason"] == "reconfigure_successful"

async def test_reconfigure_to_another_entry_aborts(
    hass: HomeAssistant, fake_matrix: FakeMatrix
) -> None:
    """Moving an entry onto a matrix another entry has is refused."""
    MockConfigEntry(
        domain=DOMAIN,
        data={"host": "matrix.local", "port": 4001},
        unique_id="matrix.local:4001",
    ).add_to_hass(hass)
    entry = await setup_integration(hass, fake_matrix.port)

    result = await _reconfigure(hass, entry, "Matrix.local", 4001)

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
    assert entry.data == {"host": "127.0.0.1", "port": fake_matrix.port}
