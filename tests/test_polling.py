"""Tests for polling when the matrix drops out or changes outside Home Assistant."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant

from .conftest import ALL_ENTITIES, FakeMatrix, entity_state, setup_integration

CONTROLS = ["matrix_output_1", "output_1_power", "hdbt_power"]


async def test_unreachable_mid_session_then_recovers(
    hass: HomeAssistant, fake_matrix: FakeMatrix
) -> None:
    """Entities go unavailable while the matrix is unreachable, then come back."""
    entry = await setup_integration(hass, fake_matrix.port)
    coordinator = entry.runtime_data
    assert all(entity_state(hass, entry, k).state != STATE_UNAVAILABLE for k in ALL_ENTITIES)

    await fake_matrix.stop()
    await coordinator.async_refresh()
    await hass.async_block_till_done()

    assert entry.state is ConfigEntryState.LOADED
    assert not coordinator.last_update_success
    for key in ALL_ENTITIES:
        assert entity_state(hass, entry, key).state == STATE_UNAVAILABLE, key

    await fake_matrix.start()
    await coordinator.async_refresh()
    await hass.async_block_till_done()

    assert coordinator.last_update_success
    for key in ALL_ENTITIES:
        assert entity_state(hass, entry, key).state != STATE_UNAVAILABLE, key
    assert entity_state(hass, entry, "matrix_output_2").state == "2"

    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_switched_off_outside_home_assistant(
    hass: HomeAssistant, fake_matrix: FakeMatrix
) -> None:
    """A matrix switched off elsewhere shows as off, and is only asked for power."""
    entry = await setup_integration(hass, fake_matrix.port)
    assert entity_state(hass, entry, "power").state == "on"

    fake_matrix.powered_on = False  # e.g. its front-panel button
    mark = len(fake_matrix.commands)
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()

    assert entity_state(hass, entry, "power").state == "off"
    for key in CONTROLS:
        assert entity_state(hass, entry, key).state == STATE_UNAVAILABLE, key
    # is_powered_on() is a name query; nothing else is sent while off.
    assert fake_matrix.commands[mark:] == ["/*Name"]

    assert await hass.config_entries.async_unload(entry.entry_id)
