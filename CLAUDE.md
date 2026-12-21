# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Overview

This is a Home Assistant custom integration for controlling AVGear HDMI Matrix switches. Users install it through the Home Assistant Marketplace (2026.11 and later, formerly HACS), or through HACS on older versions. It communicates with the device via the [`hdmimatrix`](https://github.com/marklynch/hdmimatrix) Python library over TCP (default port 4001).

The integration uses `local_polling` (30-second interval). It is developed against the `TMX44PRO AVK` (4 inputs × 4 outputs). There is no list of supported models: any device that answers the name query is accepted, and the number of selects and output switches comes from the inputs the device reports (`STA_IN`). The library only routes to outputs 1–4, though, so larger models need library changes.

## Architecture

All device communication is centralized in `coordinator.py` (`AVGearMatrixDataUpdateCoordinator`). Entities never call the `AsyncHDMIMatrix` object directly — they go through coordinator methods.

Every entity derives from `entity.py`: `AVGearMatrixEntity` sets the device info, `has_entity_name` and the unique ID (the device ID, then a suffix), and `AVGearMatrixControlEntity` adds unavailability while the matrix is off. Each platform sets `PARALLEL_UPDATES = 0`: the coordinator's lock already sends one command at a time.

The `AsyncHDMIMatrix` object is used as an async context manager for every operation (`async with self.matrix:`), meaning each call opens and closes the connection.

Key data flow:
- `__init__.py`: Entry setup — creates the coordinator, triggers the first refresh (`ConfigEntryNotReady` if unreachable), then sets up platforms. It deliberately does not power on the device, so a matrix the user switched off stays off across restarts. `async_remove_config_entry_device` refuses to remove the device in use, but allows removing a stale one.
- `coordinator.py`: Manages polling (`_async_update_data` checks `is_powered_on()` first and skips other queries while off, otherwise fetches `get_video_status_parsed()` and output/HdBT power state) and exposes action methods (`async_route_input_to_output`, `async_power_on/off`, `async_hdbt_power_on/off`, `async_output_on/off`). An action that cannot reach the matrix, or gets no reply, raises `HomeAssistantError` with a translated message (the `exceptions` section of `translations/`), so the failure shows in the UI and state is not updated; entities let it propagate. A failed poll raises `UpdateFailed` with the translated `update_failed` message, which Home Assistant also shows on the entry when setup has to retry. The device ID comes from `device_short_id(entry.data)`: the `short_id` stored in the entry by a reconfigure if there is one, otherwise `_short_device_id` (from the host normalized by `normalize_host` and the port). The matrix does not answer queries while off, so static device info (`device_info`, `num_inputs`, `num_outputs`) is loaded on the first poll that finds it on; platforms create entities that depend on it via `async_when_device_info_loaded()`.
- `select.py`: One `AvgearMatrixSelect` entity per output (1–N), reads current routing from `coordinator.data[output_num]` (unknown if the matrix reports no input for that output), calls `coordinator.async_route_input_to_output()` on change. Routing powers the output on first (so it also switches back on an output the user switched off) and updates `output_power_status`; the select then calls `async_update_listeners()` so the output's switch updates too.
- `switch.py`: Three kinds of switch, each calling the matching coordinator action:
  - `AvgearMatrixPowerSwitch`: matrix power, from `coordinator.is_powered_on`. Created at setup, so a matrix that was off can be switched on.
  - `AvgearMatrixHdbtPowerSwitch`: HdBT power. Created only when the device type contains "HDBaseT".
  - `AvgearMatrixOutputSwitch`: one per output, from `coordinator.output_power_status`.

  The HdBT and output switches (and the selects) are created once the device details load, and are unavailable while the matrix is off or the last poll failed. After a change, the power and HdBT switches call `async_update_listeners()` so every entity updates at once, because a refresh requested within 10 seconds of the last one is delayed.
- `sensor.py`: Diagnostic sensors for the device name, type, firmware version, input and output counts, and `hdmimatrix` library version, each read by its description's `value_fn`. Created at setup; the device details show as unknown until they load. The port counts and library version are disabled by default.
- `diagnostics.py`: Config entry diagnostics with the coordinator's state. The host is redacted, and taken out of the last error; the entry title, which contains it, is left out.
- `config_flow.py`: Single-step user flow taking a host (IP address or hostname, whitespace stripped) and port (1–65535). It refuses a host and port already configured, comparing hosts normalized by `normalize_host`. It then connects, powers the matrix on, waits `POWER_ON_DELAY` and checks that the device answers the name query (`unsupported_model` if not, `cannot_connect` if unreachable). The reconfigure step changes the host and port with the same checks, refusing a host and port another entry has. It stores the entry's current device ID as `short_id` (kept from an earlier reconfigure), so the device and entity IDs stay the same, and updates the title only if it is still the one made at setup.

## Versioning and releases

`version` in `manifest.json` is the single source of truth: never push release tags by hand. To release, open one pull request that:
- bumps `version` in `manifest.json` (x.y.z, higher than the latest release)
- moves the `[Unreleased]` entries in `CHANGELOG.md` under a new `## [x.y.z] - YYYY-MM-DD` heading, and leaves an empty `[Unreleased]` section with the usual subheadings

Merging it starts the release: `.github/workflows/release.yml` runs the tests and validation, waits for approval on the `release` environment (the run's "Review deployments" button), then creates the `vx.y.z` tag and the GitHub release (which is what the Marketplace and HACS offer), with that changelog section as the notes. A tag created this way doesn't start other workflows, so anything that must happen on release belongs in `release.yml`.

`.github/scripts/release_check.py` runs on every pull request and push to `main`. It checks that the `hdmimatrix` pin is the same in `manifest.json`, `requirements_test.txt` and the install command below, and, when the version has no tag yet, that it is higher than the latest release and has a non-empty changelog section. `tests/test_release_check.py` covers it.

## Brand images

The icon and logo live in `brand/` inside the integration (Home Assistant 2026.3+ serves them from there; hassfest checks their sizes). Copies also sit in the `home-assistant/brands` repository's legacy `custom_integrations/avgear_matrix/` folder for older Home Assistant versions.

## Translations

Entity names and config flow strings live in `translations/`. The `en.json` is the source of truth; `es.json` and `fr.json` mirror its structure. The `matrix_output` select entity uses the `{number}` placeholder.

## Development Setup

This integration runs inside Home Assistant. For local development, copy or symlink `custom_components/avgear_matrix/` into your HA `config/custom_components/` directory and restart HA.

Install the `hdmimatrix` library (used by HA):
```bash
pip install hdmimatrix==0.10.0
```

## Tests

Tests use `pytest-homeassistant-custom-component`, which runs a real Home Assistant (it needs Python 3.14). They run on every push to `main` and every pull request (`.github/workflows/tests.yml`).

```bash
pip install -r requirements_test.txt
python3 -m pytest
```

`.github/workflows/validate.yml` runs hassfest and HACS validation on the same triggers and weekly. `release.yml` runs both before releasing. To run hassfest locally: `docker run --rm --platform linux/amd64 -v "$PWD/custom_components:/github/workspace/custom_components:ro" ghcr.io/home-assistant/hassfest`.

`tests/conftest.py` provides a `fake_matrix` fixture: a local TCP server speaking the matrix's ASCII protocol that, like the real device, answers only power commands while off. It tracks routing, output power and HdBT power, so commands change what later queries report. Parametrize it indirectly to set its options, e.g. `@pytest.mark.parametrize("fake_matrix", [{"powered_on": False}], indirect=True)`:
- `powered_on`, `device_type` (`"HDBaseT Matrix"` by default; anything without "HDBaseT" has no HdBT switch), `name` (`""` for none), `ports` (number of inputs `STA_IN` reports, 4 by default)
- `boot_time`: seconds after power-on during which it answers nothing. An autouse fixture sets `POWER_ON_DELAY` to 0 so tests do not wait; patch it back to test the wait.

An autouse fixture creates entities that are disabled by default as enabled, so tests can read every state; mark a test `@pytest.mark.default_enabled_entities` to keep the defaults.

Assert on `fake_matrix.commands` to check what was sent. `await fake_matrix.stop()` / `start()` take it off the network and bring it back on the same port. `conftest.py` also has `setup_integration()`, `entity_keys()`, `entity_state()` and `ALL_ENTITIES`. It also replaces the plugin's session-wide `mock_bluetooth_adapters` fixture with a no-op: that fixture patches Bluetooth library internals, and a Bluetooth release that renames one breaks every test, though this integration does not use Bluetooth.

Test files: `test_init.py` (setup), `test_config_flow.py`, `test_controls.py` (commands sent by each control), `test_polling.py` (unreachable and switched-off matrix), `test_entities.py` (sensors, device entry, reload, port counts), `test_release_check.py` (the release check), and `test_device_id.py`, which pins known device IDs: the ID is part of every entity ID, so only change those values as a deliberate, documented breaking change. `config-flow-test-coverage` and `test-coverage` are `done` in `quality_scale.yaml`. Nothing checks `quality_scale.yaml` for a custom integration (hassfest skips it, and Home Assistant reports every custom integration's quality scale as "custom"), so keep it accurate by hand, and add any rule hassfest's `quality_scale.py` gains.

Keep `hdmimatrix` in `requirements_test.txt` in step with `manifest.json`.
