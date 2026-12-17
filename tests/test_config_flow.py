"""Tests for the AVGear Matrix config flow."""

from __future__ import annotations

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from homeassistant.config_entries import SOURCE_USER
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType

from custom_components.avgear_matrix.const import DOMAIN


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
