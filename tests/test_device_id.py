"""Tests that device IDs stay the same.

The device ID is part of every entity's unique ID and the device name. If it
changes, every user's entities are renamed and their automations break, as
has happened twice already. These tests pin known values, so any change to
how the ID is built fails here first. Only update the expected values as a
deliberate, documented breaking change.
"""

from __future__ import annotations

import pytest

from custom_components.avgear_matrix.coordinator import (
    _short_device_id,
    normalize_host,
)


@pytest.mark.parametrize(
    ("host", "port", "expected"),
    [
        ("192.168.0.178", 4001, "VYX9YXSY"),
        ("matrix.local", 4001, "3PQ6H8C4"),
        ("::1", 4001, "RGTZVS2M"),
        ("2001:db8::1", 4001, "V2F3EQCA"),
        # The hash starts with zero bits: the ID is still padded to 8.
        ("matrix62.local", 4001, "0EFMR8ZS"),
    ],
)
def test_device_id_known_values(host: str, port: int, expected: str) -> None:
    """Device IDs match the values released so far."""
    assert _short_device_id(host, port) == expected


def test_device_id_depends_on_port() -> None:
    """The same host on another port is another device."""
    assert _short_device_id("192.168.0.178", 4002) != _short_device_id(
        "192.168.0.178", 4001
    )


@pytest.mark.parametrize(
    ("host", "expected"),
    [
        ("192.168.0.178", "192.168.0.178"),
        ("matrix.local", "matrix.local"),
        ("Matrix.LOCAL", "matrix.local"),
        ("::1", "::1"),
        ("0:0:0:0:0:0:0:1", "::1"),
        ("0000:0000::0001", "::1"),
        ("2001:DB8:0:0::1", "2001:db8::1"),
        (" 192.168.0.178", "192.168.0.178"),
        ("matrix.local \t", "matrix.local"),
    ],
)
def test_normalize_host(host: str, expected: str) -> None:
    """Case, IPv6 spellings and surrounding whitespace all normalise away."""
    assert normalize_host(host) == expected


@pytest.mark.parametrize(
    "host", ["0:0:0:0:0:0:0:1", "Matrix.local", " matrix.local "]
)
def test_device_id_ignores_spelling(host: str) -> None:
    """Every spelling of a host gives the same device ID."""
    canonical = {"0:0:0:0:0:0:0:1": "::1"}.get(host, "matrix.local")
    assert _short_device_id(host, 4001) == _short_device_id(canonical, 4001)
