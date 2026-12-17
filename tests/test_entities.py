"""Tests for sensor values, the device entry, reloading and port counts."""

from __future__ import annotations

from importlib.metadata import version

import pytest

from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr

from custom_components.avgear_matrix.const import DOMAIN

from .conftest import (
    ALL_ENTITIES,
    FakeMatrix,
    entity_keys,
    entity_state,
    setup_integration,
)


async def test_sensor_values(hass: HomeAssistant, fake_matrix: FakeMatrix) -> None:
    """The diagnostic sensors show what the matrix reports."""
    entry = await setup_integration(hass, fake_matrix.port)

    assert entity_state(hass, entry, "device_name").state == "TMX44PRO AVK"
    assert entity_state(hass, entry, "device_type").state == "HDBaseT Matrix"
    assert entity_state(hass, entry, "firmware_version").state == "V1.02"
    assert entity_state(hass, entry, "num_inputs").state == "4"
    assert entity_state(hass, entry, "num_outputs").state == "4"
    assert entity_state(hass, entry, "lib_version").state == version("hdmimatrix")

    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_device_entry(hass: HomeAssistant, fake_matrix: FakeMatrix) -> None:
    """One device is registered, with its identifiers, maker, model and link."""
    entry = await setup_integration(hass, fake_matrix.port)
    coordinator = entry.runtime_data

    devices = dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)
    assert len(devices) == 1
    device = devices[0]
    assert device.identifiers == {(DOMAIN, coordinator.device_id)}
    assert device.manufacturer == "AVGear"
    assert device.model == "TMX44PRO AVK"
    assert device.name == f"AVGear Matrix {coordinator.short_id}"
    assert device.configuration_url == "http://127.0.0.1"

    assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.parametrize("fake_matrix", [{"powered_on": False}], indirect=True)
async def test_device_model_filled_in_once_switched_on(
    hass: HomeAssistant, fake_matrix: FakeMatrix
) -> None:
    """A device registered while the matrix was off gets its model later."""
    entry = await setup_integration(hass, fake_matrix.port)
    registry = dr.async_get(hass)
    (device,) = dr.async_entries_for_config_entry(registry, entry.entry_id)
    assert device.model is None

    await hass.services.async_call(
        "switch",
        "turn_on",
        {"entity_id": entity_state(hass, entry, "power").entity_id},
        blocking=True,
    )
    await hass.async_block_till_done()

    (device,) = dr.async_entries_for_config_entry(registry, entry.entry_id)
    assert device.model == "TMX44PRO AVK"

    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_reload_keeps_entities(hass: HomeAssistant, fake_matrix: FakeMatrix) -> None:
    """Unloading and reloading the entry leaves the same entities, once each."""
    entry = await setup_integration(hass, fake_matrix.port)
    assert entity_keys(hass, entry) == ALL_ENTITIES

    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()

    assert entity_keys(hass, entry) == ALL_ENTITIES
    assert entity_state(hass, entry, "matrix_output_3").state == "3"
    assert len(dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)) == 1

    assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.parametrize("fake_matrix", [{"ports": 8}], indirect=True)
async def test_port_count_from_device(hass: HomeAssistant, fake_matrix: FakeMatrix) -> None:
    """A matrix that reports 8 ports gets 8 output selects with 8 inputs each.

    The output count is taken from the input count, which assumes a square
    matrix, and hdmimatrix only routes outputs 1-4 for now (review findings
    I2 and L13). This test covers entity creation only.
    """
    entry = await setup_integration(hass, fake_matrix.port)
    keys = entity_keys(hass, entry)

    assert [k for k in keys if k.startswith("matrix_output_")] == [
        f"matrix_output_{n}" for n in range(1, 9)
    ]
    assert sum(k.startswith("output_") and k.endswith("_power") for k in keys) == 8
    assert entity_state(hass, entry, "num_inputs").state == "8"
    select = entity_state(hass, entry, "matrix_output_8")
    assert select.attributes["options"] == [str(n) for n in range(1, 9)]
    assert select.state == "8"

    assert await hass.config_entries.async_unload(entry.entry_id)
