"""Tests for setting up the AVGear Matrix integration."""

from __future__ import annotations

from unittest.mock import patch

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant

from .conftest import (
    ALL_ENTITIES,
    FakeMatrix,
    entity_keys as _entity_keys,
    entity_state as _state,
    setup_integration as _setup,
)


@pytest.mark.parametrize("fake_matrix", [{"powered_on": False}], indirect=True)
async def test_off_at_startup_stays_off(
    hass: HomeAssistant, fake_matrix: FakeMatrix
) -> None:
    """A matrix that is off at startup is not powered on.

    Entities that depend on the device details appear once it is switched on.
    """
    entry = await _setup(hass, fake_matrix.port)

    assert entry.state is ConfigEntryState.LOADED
    assert "PowerON" not in fake_matrix.commands
    assert not fake_matrix.powered_on
    assert _entity_keys(hass, entry) == [
        "device_name",
        "device_type",
        "firmware_version",
        "lib_version",
        "num_inputs",
        "num_outputs",
        "power",
    ]
    assert _state(hass, entry, "power").state == "off"
    assert _state(hass, entry, "device_name").state == "unknown"
    assert _state(hass, entry, "lib_version").state not in ("unknown", "unavailable")

    await hass.services.async_call(
        "switch",
        "turn_on",
        {"entity_id": _state(hass, entry, "power").entity_id},
        blocking=True,
    )
    await hass.async_block_till_done()

    assert fake_matrix.powered_on
    assert _entity_keys(hass, entry) == ALL_ENTITIES
    assert _state(hass, entry, "device_name").state == "TMX44PRO AVK"
    assert _state(hass, entry, "matrix_output_2").state == "2"

    # Later polls do not add the entities again.
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    assert _entity_keys(hass, entry) == ALL_ENTITIES

    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_on_at_startup(hass: HomeAssistant, fake_matrix: FakeMatrix) -> None:
    """A matrix that is on at startup gets every entity, with no power-on."""
    entry = await _setup(hass, fake_matrix.port)

    assert entry.state is ConfigEntryState.LOADED
    assert "PowerON" not in fake_matrix.commands
    assert _entity_keys(hass, entry) == ALL_ENTITIES
    assert _state(hass, entry, "device_name").state == "TMX44PRO AVK"
    assert _state(hass, entry, "matrix_output_3").state == "3"

    assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.parametrize("fake_matrix", [{"device_type": "HDMI Matrix"}], indirect=True)
async def test_no_hdbt_switch_without_hdbaset(
    hass: HomeAssistant, fake_matrix: FakeMatrix
) -> None:
    """Models without HDBaseT get no HdBT power switch."""
    entry = await _setup(hass, fake_matrix.port)

    assert _entity_keys(hass, entry) == [k for k in ALL_ENTITIES if k != "hdbt_power"]

    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_unreachable_matrix_retries_setup(
    hass: HomeAssistant, socket_enabled: None
) -> None:
    """An unreachable matrix leaves the entry to be retried, not failed."""
    entry = await _setup(hass, 1)  # nothing listens on port 1

    assert entry.state is ConfigEntryState.SETUP_RETRY
    # The reason shown on the entry is translated.
    assert entry.error_reason_translation_key == "update_failed"


async def _turn_on(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    await hass.services.async_call(
        "switch",
        "turn_on",
        {"entity_id": _state(hass, entry, "power").entity_id},
        blocking=True,
    )
    await hass.async_block_till_done()


@pytest.mark.parametrize(
    "fake_matrix", [{"powered_on": False, "boot_time": 3.0}], indirect=True
)
async def test_power_on_waits_for_boot(
    hass: HomeAssistant, fake_matrix: FakeMatrix
) -> None:
    """Switching the matrix on waits for it to boot before polling it.

    Polled too soon, it gives no name, so the poll would read it as off and
    the entities that need its details would not appear until the next poll.
    """
    entry = await _setup(hass, fake_matrix.port)

    with patch("custom_components.avgear_matrix.coordinator.POWER_ON_DELAY", 3.0):
        await _turn_on(hass, entry)

    assert _state(hass, entry, "power").state == "on"
    assert _entity_keys(hass, entry) == ALL_ENTITIES

    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_device_detail_error_does_not_block_setup(
    hass: HomeAssistant, fake_matrix: FakeMatrix
) -> None:
    """A device detail the library cannot read falls back, not fails setup."""
    with patch(
        "hdmimatrix.AsyncHDMIMatrix.get_input_status_parsed",
        side_effect=ValueError("unexpected reply"),
    ):
        entry = await _setup(hass, fake_matrix.port)

    assert entry.state is ConfigEntryState.LOADED
    assert _entity_keys(hass, entry) == ALL_ENTITIES
    assert _state(hass, entry, "device_name").state == "TMX44PRO AVK"
    assert _state(hass, entry, "num_inputs").state == "4"

    assert await hass.config_entries.async_unload(entry.entry_id)
