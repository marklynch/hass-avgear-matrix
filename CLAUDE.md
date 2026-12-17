# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Overview

This is a Home Assistant custom integration (HACS-compatible) for controlling AVGear HDMI Matrix switches. It communicates with the device via the [`hdmimatrix`](https://github.com/marklynch/hdmimatrix) Python library over TCP (default port 4001).

The integration uses `local_polling` (30-second interval) and supports the `TMX44PRO AVK` model (4 inputs × 4 outputs). Adding new models requires adding an entry to `SUPPORTED_MODELS` in `const.py`.

## Architecture

All device communication is centralized in `coordinator.py` (`AVGearMatrixDataUpdateCoordinator`). Entities never call the `AsyncHDMIMatrix` object directly — they go through coordinator methods.

The `AsyncHDMIMatrix` object is used as an async context manager for every operation (`async with self.matrix:`), meaning each call opens and closes the connection.

Key data flow:
- `__init__.py`: Entry setup — creates the coordinator, triggers the first refresh (`ConfigEntryNotReady` if unreachable), then sets up platforms. It deliberately does not power on the device, so a matrix the user switched off stays off across restarts.
- `coordinator.py`: Manages polling (`_async_update_data` checks `is_powered_on()` first and skips other queries while off, otherwise fetches `get_video_status_parsed()` and output/HdBT power state) and exposes action methods (`async_route_input_to_output`, `async_power_on`, `async_power_off`). The matrix does not answer queries while off, so static device info (`device_info`, `num_inputs`, `num_outputs`) is loaded on the first poll that finds it on; platforms create entities that depend on it via `async_when_device_info_loaded()`.
- `select.py`: One `AvgearMatrixSelect` entity per output (1–N), reads current routing from `coordinator.data[output_num]`, calls `coordinator.async_route_input_to_output()` on change.
- `button.py`: Power On / Power Off buttons, trigger coordinator refresh after press.
- `switch.py`: Single `AvgearMatrixPowerSwitch` entity; reads `coordinator.is_powered_on` (polled via `is_powered_on()` in `_async_update_data`), calls `coordinator.async_power_on/off()` on toggle.
- `config_flow.py`: Single-step user flow — takes host IP, validates by connecting and checking device name against `SUPPORTED_MODELS`.

## Versioning

Both `manifest.json` and `CHANGELOG.md` must be updated together when releasing. The `hdmimatrix` library version in `requirements` must also match.

## Translations

Entity names and config flow strings live in `translations/`. The `en.json` is the source of truth; `es.json` and `fr.json` mirror its structure. The `matrix_output` select entity uses the `{number}` placeholder.

## Development Setup

This integration runs inside Home Assistant. For local development, copy or symlink `custom_components/avgear_matrix/` into your HA `config/custom_components/` directory and restart HA.

Install the `hdmimatrix` library (used by HA):
```bash
pip install hdmimatrix==0.2.0
```

## Tests

Tests use `pytest-homeassistant-custom-component`, which runs a real Home Assistant (it needs Python 3.13). They run on every push to `main` and every pull request (`.github/workflows/tests.yml`).

```bash
pip install -r requirements_test.txt
python3 -m pytest
```

`tests/conftest.py` provides a `fake_matrix` fixture: a local TCP server speaking the matrix's ASCII protocol that, like the real device, answers only power commands while off. Parametrize it indirectly to set its state, e.g. `@pytest.mark.parametrize("fake_matrix", [{"powered_on": False}], indirect=True)`. Assert on `fake_matrix.commands` to check what was sent.

The config flow is fully covered (`config-flow-test-coverage` is `done` in `quality_scale.yaml`); the rest of the integration is not yet (`test-coverage` remains `todo`). The fake's `name` option sets the name it reports (`""` for none). The fake can also simulate a boot delay after power-on (`boot_time`); an autouse fixture sets `POWER_ON_DELAY` to 0 so tests do not wait for it. Keep `hdmimatrix` in `requirements_test.txt` in step with `manifest.json`.
