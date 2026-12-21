"""Tests for sensor values, the device entry, reloading and port counts."""

from __future__ import annotations

from importlib.metadata import version

import pytest
from pytest_homeassistant_custom_component.components.diagnostics import (
    get_diagnostics_for_config_entry,
)
from pytest_homeassistant_custom_component.typing import (
    ClientSessionGenerator,
    WebSocketGenerator,
)

from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.setup import async_setup_component

from custom_components.avgear_matrix.const import DOMAIN
from custom_components.avgear_matrix.coordinator import configuration_url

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


@pytest.mark.parametrize("fake_matrix", [{"name": "N" * 300}], indirect=True)
async def test_long_device_name_is_truncated(
    hass: HomeAssistant, fake_matrix: FakeMatrix
) -> None:
    """A device string longer than a state allows is cut to 255 characters."""
    entry = await setup_integration(hass, fake_matrix.port)

    assert entity_state(hass, entry, "device_name").state == "N" * 255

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


@pytest.mark.parametrize(
    ("host", "url"),
    [
        ("192.168.1.20", "http://192.168.1.20"),
        ("fd00::20", "http://[fd00::20]"),
        ("matrix.local", "http://matrix.local"),
    ],
)
def test_configuration_url(host: str, url: str) -> None:
    """The device page link puts an IPv6 address in brackets."""
    assert configuration_url(host) == url


async def _remove_device(
    hass: HomeAssistant, hass_ws_client: WebSocketGenerator, device_id: str, entry_id: str
) -> bool:
    """Ask to remove a device from the entry, as the UI does; return whether it went."""
    assert await async_setup_component(hass, "config", {})
    client = await hass_ws_client(hass)
    await client.send_json_auto_id(
        {
            "type": "config/device_registry/remove_config_entry",
            "config_entry_id": entry_id,
            "device_id": device_id,
        }
    )
    return (await client.receive_json())["success"]


async def test_active_device_cannot_be_removed(
    hass: HomeAssistant, hass_ws_client: WebSocketGenerator, fake_matrix: FakeMatrix
) -> None:
    """The matrix in use cannot be deleted from the UI, but a stale device can."""
    entry = await setup_integration(hass, fake_matrix.port)
    registry = dr.async_get(hass)
    (active,) = dr.async_entries_for_config_entry(registry, entry.entry_id)
    stale = registry.async_get_or_create(
        config_entry_id=entry.entry_id, identifiers={(DOMAIN, "avgear_matrix_OLD00000")}
    )

    assert not await _remove_device(hass, hass_ws_client, active.id, entry.entry_id)
    assert registry.async_get(active.id) is not None

    assert await _remove_device(hass, hass_ws_client, stale.id, entry.entry_id)
    assert registry.async_get(stale.id) is None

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


@pytest.mark.default_enabled_entities
async def test_rarely_needed_sensors_disabled_by_default(
    hass: HomeAssistant, fake_matrix: FakeMatrix
) -> None:
    """The port counts and library version are created disabled."""
    entry = await setup_integration(hass, fake_matrix.port)
    prefix = f"{entry.runtime_data.device_id}_"

    disabled = sorted(
        e.unique_id.removeprefix(prefix)
        for e in er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
        if e.disabled_by is er.RegistryEntryDisabler.INTEGRATION
    )

    assert disabled == ["lib_version", "num_inputs", "num_outputs"]


async def test_diagnostics(
    hass: HomeAssistant, hass_client: ClientSessionGenerator, fake_matrix: FakeMatrix
) -> None:
    """Diagnostics give the device state, without the matrix's address."""
    entry = await setup_integration(hass, fake_matrix.port)
    assert await async_setup_component(hass, "diagnostics", {})
    # Fail one poll, so the last error is included.
    await fake_matrix.stop()
    await entry.runtime_data.async_refresh()

    diagnostics = await get_diagnostics_for_config_entry(hass, hass_client, entry)

    assert diagnostics["entry_data"] == {"host": "**REDACTED**", "port": fake_matrix.port}
    assert diagnostics["device_id"] == entry.runtime_data.device_id
    assert diagnostics["device_info"]["model"]
    assert diagnostics["is_powered_on"] is True
    assert diagnostics["routing"] == {"1": 1, "2": 2, "3": 3, "4": 4}
    assert diagnostics["last_update_success"] is False
    assert diagnostics["last_exception"]
    assert "127.0.0.1" not in str(diagnostics)
