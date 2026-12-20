"""Tests that the controls send the right commands and update their state."""

from __future__ import annotations

import asyncio
from unittest.mock import patch

import pytest

from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError

from custom_components.avgear_matrix.const import DOMAIN

from .conftest import FakeMatrix, entity_state, setup_integration


async def _call(
    hass: HomeAssistant, domain: str, service: str, entity_id: str, **data: str
) -> None:
    await hass.services.async_call(
        domain, service, {"entity_id": entity_id, **data}, blocking=True
    )
    await hass.async_block_till_done()


def _sent_since(fake_matrix: FakeMatrix, mark: int) -> list[str]:
    """Commands the matrix received after the first mark commands."""
    return fake_matrix.commands[mark:]


async def test_select_routes_input(hass: HomeAssistant, fake_matrix: FakeMatrix) -> None:
    """Choosing an input powers the output on, routes it, and updates at once."""
    entry = await setup_integration(hass, fake_matrix.port)
    select = entity_state(hass, entry, "matrix_output_2")
    assert select.state == "2"
    mark = len(fake_matrix.commands)

    await _call(hass, "select", "select_option", select.entity_id, option="3")

    sent = _sent_since(fake_matrix, mark)
    assert sent[:2] == ["@OUT02", "OUT02:03"]
    assert fake_matrix.routing[2] == 3
    assert entity_state(hass, entry, "matrix_output_2").state == "3"
    # The state came from the action, not from a poll.
    assert "STA_VIDEO" not in sent

    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_select_powers_output_on(
    hass: HomeAssistant, fake_matrix: FakeMatrix
) -> None:
    """Routing to an output that is off switches it on, and its switch shows it at once."""
    entry = await setup_integration(hass, fake_matrix.port)
    switch = entity_state(hass, entry, "output_2_power")
    await _call(hass, "switch", "turn_off", switch.entity_id)
    assert entity_state(hass, entry, "output_2_power").state == "off"

    # Within the refresh cooldown, so only the action itself can update the switch.
    select = entity_state(hass, entry, "matrix_output_2")
    await _call(hass, "select", "select_option", select.entity_id, option="3")

    assert fake_matrix.output_power[2]
    assert entity_state(hass, entry, "output_2_power").state == "on"

    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_select_unknown_input(hass: HomeAssistant, fake_matrix: FakeMatrix) -> None:
    """An output the matrix reports no input for shows unknown, not input 1."""
    del fake_matrix.routing[2]
    entry = await setup_integration(hass, fake_matrix.port)

    assert entity_state(hass, entry, "matrix_output_2").state == STATE_UNKNOWN
    assert entity_state(hass, entry, "matrix_output_1").state == "1"

    assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.parametrize(
    ("key", "off_command", "on_command"),
    [
        ("output_1_power", "$OUT01", "@OUT01"),
        ("output_4_power", "$OUT04", "@OUT04"),
        ("hdbt_power", "PHDBTOFF", "PHDBTON"),
        ("power", "PowerOFF", "PowerON"),
    ],
)
async def test_switch_on_off(
    hass: HomeAssistant,
    fake_matrix: FakeMatrix,
    key: str,
    off_command: str,
    on_command: str,
) -> None:
    """Switches send their commands and show the new state straight away.

    Both changes happen within Home Assistant's 10-second refresh cooldown,
    so the second one shows only if the switch updates its own state.
    """
    entry = await setup_integration(hass, fake_matrix.port)
    switch = entity_state(hass, entry, key)
    assert switch.state == "on"

    mark = len(fake_matrix.commands)
    await _call(hass, "switch", "turn_off", switch.entity_id)
    assert off_command in _sent_since(fake_matrix, mark)
    assert entity_state(hass, entry, key).state == "off"

    mark = len(fake_matrix.commands)
    await _call(hass, "switch", "turn_on", switch.entity_id)
    assert on_command in _sent_since(fake_matrix, mark)
    assert entity_state(hass, entry, key).state == "on"

    assert await hass.config_entries.async_unload(entry.entry_id)


CONTROLS = ["matrix_output_1", "matrix_output_4", "output_1_power", "hdbt_power"]


async def test_power_off_makes_controls_unavailable(
    hass: HomeAssistant, fake_matrix: FakeMatrix
) -> None:
    """Turning power off sends PowerOFF and makes the other controls unavailable."""
    entry = await setup_integration(hass, fake_matrix.port)
    power = entity_state(hass, entry, "power")
    assert power.state == "on"
    assert all(entity_state(hass, entry, k).state != STATE_UNAVAILABLE for k in CONTROLS)

    await _call(hass, "switch", "turn_off", power.entity_id)

    assert "PowerOFF" in fake_matrix.commands
    assert not fake_matrix.powered_on
    assert entity_state(hass, entry, "power").state == "off"
    for key in CONTROLS:
        assert entity_state(hass, entry, key).state == STATE_UNAVAILABLE, key

    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_power_on_when_already_on_does_not_wait(
    hass: HomeAssistant, fake_matrix: FakeMatrix
) -> None:
    """Turning on a matrix that is already on skips the boot wait."""
    entry = await setup_integration(hass, fake_matrix.port)
    power = entity_state(hass, entry, "power")
    assert power.state == "on"

    with patch("custom_components.avgear_matrix.coordinator.POWER_ON_DELAY", 60):
        async with asyncio.timeout(15):
            await _call(hass, "switch", "turn_on", power.entity_id)

    assert fake_matrix.commands.count("PowerON") == 1
    assert entity_state(hass, entry, "power").state == "on"

    assert await hass.config_entries.async_unload(entry.entry_id)


# Each control: (domain, service, entity key, service data, translation key).
FAILING_ACTIONS = [
    ("select", "select_option", "matrix_output_2", {"option": "3"}, "route_failed"),
    ("switch", "turn_off", "output_1_power", {}, "output_off_failed"),
    ("switch", "turn_off", "hdbt_power", {}, "hdbt_power_off_failed"),
    ("switch", "turn_off", "power", {}, "power_off_failed"),
]


@pytest.mark.parametrize(
    ("domain", "service", "key", "data", "translation_key"), FAILING_ACTIONS
)
async def test_action_fails_when_unreachable(
    hass: HomeAssistant,
    fake_matrix: FakeMatrix,
    domain: str,
    service: str,
    key: str,
    data: dict[str, str],
    translation_key: str,
) -> None:
    """An action on an unreachable matrix raises, and the state stays as it was."""
    entry = await setup_integration(hass, fake_matrix.port)
    before = entity_state(hass, entry, key).state
    # No poll runs before the action, so the entity is still available.
    await fake_matrix.stop()

    with pytest.raises(HomeAssistantError) as exc_info:
        await _call(hass, domain, service, entity_state(hass, entry, key).entity_id, **data)

    assert exc_info.value.translation_domain == DOMAIN
    assert exc_info.value.translation_key == translation_key
    assert entity_state(hass, entry, key).state == before

    assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.parametrize(
    ("domain", "service", "key", "data", "translation_key"), FAILING_ACTIONS
)
async def test_action_fails_without_reply(
    hass: HomeAssistant,
    fake_matrix: FakeMatrix,
    domain: str,
    service: str,
    key: str,
    data: dict[str, str],
    translation_key: str,
) -> None:
    """A command the matrix does not answer raises, and the state stays as it was."""
    entry = await setup_integration(hass, fake_matrix.port)
    before = entity_state(hass, entry, key).state
    answer = fake_matrix.reply
    # Answer queries as usual, but ignore the command itself.
    commands = ("OUT02:03", "$OUT01", "PHDBTOFF", "PowerOFF")
    fake_matrix.reply = lambda cmd: "" if cmd in commands else answer(cmd)

    with pytest.raises(HomeAssistantError) as exc_info:
        await _call(hass, domain, service, entity_state(hass, entry, key).entity_id, **data)

    assert exc_info.value.translation_key == translation_key
    assert exc_info.value.translation_placeholders["error"] == "the matrix did not reply"
    assert entity_state(hass, entry, key).state == before

    assert await hass.config_entries.async_unload(entry.entry_id)
