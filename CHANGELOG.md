# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]
### Added
- Reconfigure: change a matrix's host or port from its entry under **Settings** > **Devices & services**, for example after it gets a new address. The device and its entities stay the same
- Diagnostics, downloadable from the device page, with the matrix's state and last error. The matrix's address is left out
- README sections on use cases, supported devices and functions, data updates, examples, known limitations, troubleshooting and removing the integration, and on what setup asks for
### Changed
- The Inputs, Outputs and Library Version sensors are disabled by default when the integration is set up. Existing ones stay enabled
- Setup and polling errors are translated, including the reason shown on an entry whose setup is retried
- The switches have the `switch` device class
- Every entity now derives from one base entity in `entity.py`, and each platform sets `PARALLEL_UPDATES`
- `quality_scale.yaml`: every rule is now `done` or `exempt` (discovery and repair issues), except `strict-typing`
### Removed
### Fixed
### Deprecated
### Security

## [1.3.0] - 2026-12-21
### Changed
- Updated `hdmimatrix` to 0.10.0. It changes nothing in Home Assistant: it is now tested on Python 3.14, the version Home Assistant uses, and no longer supports Python 3.10
- The tests now run against Home Assistant 2026.10 on Python 3.14, instead of Home Assistant 2026.2 on Python 3.13
- The README's install instructions cover the Home Assistant Marketplace, which replaces HACS from Home Assistant 2026.11, and keep HACS for older versions. The minimum Home Assistant version now matches `hacs.json` (2025.8.0)
- `quality_scale.yaml` brought up to date: rules the integration meets are `done`, rules that don't apply are `exempt` with the reason
- The tests no longer depend on Home Assistant's Bluetooth libraries. A test fixture patched one of their functions, so a Bluetooth release that renamed it (`habluetooth` 10) broke every test
### Fixed
- A failed route, power or output change now shows an error in Home Assistant instead of looking successful. This covers both an unreachable matrix and a command it does not answer, and the entity keeps its previous state
- Choosing an input for an output that was switched off turns the output on, and its switch now shows that straight away instead of after the next poll
- An output's select shows unknown when the matrix reports no input for it, instead of input 1
- The setup form refuses a port outside 1–65535
- The device page link works for a matrix set up by IPv6 address
- The device in use can no longer be deleted from the device page; a stale device left from before a device ID change still can
- Device details longer than 255 characters (the most a sensor state can hold) are cut short instead of breaking their sensors

## [1.2.0] - 2026-12-19
### Added
- hassfest and HACS validation workflow, run on every push to `main`, every pull request and weekly
- Dependabot configuration, which opens a monthly PR to update the pinned GitHub Actions
- Release workflow: merging a pull request that bumps `version` in `manifest.json` creates the tag and GitHub release, after checking the changelog and `hdmimatrix` pins, running the tests and validation, and a maintainer's approval
- `issue_tracker`, `categories` (`media_entertainment.tv_streaming`) and `connectivity` (`network`) in `manifest.json`
- `loggers` in `manifest.json`, so enabling debug logging for the integration also shows the `hdmimatrix` library's messages
- Brand icon and logo in `custom_components/avgear_matrix/brand/`, which Home Assistant 2026.3 and later use in place of the brands repository
### Removed
- The `icon` key from `manifest.json`, which is not a manifest field, and `iot_class` from `hacs.json`, which HACS does not accept
### Changed
- Updated `hdmimatrix` to 0.9.1
- The `hdmimatrix` library no longer logs every connect and disconnect (some twice) or an error on every poll while the matrix is offline. Its messages now appear only with debug logging turned on for the integration
- `integration_type` is now `device` instead of the default `hub`, since each entry is one matrix
### Fixed
- The host and port fields in the setup form had no labels
- The setup form showed no message when the device did not answer like an AVGear matrix (`unsupported_model`)
- The output selects did not get their icon
- An output switch turned off and on again within a second showed as off until the next poll (`hdmimatrix` 0.9.0)
- An unreachable matrix could hold up every action for around two minutes while a connection attempt hung; connecting now gives up after 5 seconds (`hdmimatrix` 0.9.0)
- A reply that arrived late could be read as the answer to the next query, showing the wrong value until the next poll (`hdmimatrix` 0.9.0)

## [1.1.0] - 2026-12-18
### Changed
- Updated `hdmimatrix` to 0.8.0
- The matrix is no longer powered on every time Home Assistant starts or the integration reloads, so it stays off if it was switched off. If it is off at startup, its controls show as unavailable, and the output selects, output switches and HdBT switch appear once it is switched on. It is still powered on once when the device is first added
- Polls of a powered-off matrix no longer send queries it does not answer, which made each poll take several seconds
- ⚠️ **Breaking**: The device identifier is now always 8 Crockford Base32 characters derived from a hash of the host and port, whether the device was set up by IP address or hostname (e.g. `AVGear Matrix VYX9YXSY`). Devices set up by IP address get a new identifier, so their device name and entity IDs change. Existing scripts, automations, and dashboards referencing entity IDs will need to be updated, and the old entities left behind can be removed
### Fixed
- Connection failures are now handled correctly. The `hdmimatrix` library raises `RuntimeError` when it cannot connect, which was not being caught:
  - Setup now retries automatically when the matrix is offline at Home Assistant startup, instead of failing until manually reloaded
  - The config flow shows "Failed to connect" instead of "Unknown error" for an unreachable host
  - Polling an unreachable device no longer logs a full traceback every 30 seconds
- Setting up a device by hostname (e.g. `matrix.local`) no longer fails
- A brief network glitch during a poll no longer reads as the matrix being switched off, which flipped the power switch to off (triggering any automations on it) and made the controls unavailable until the next poll. `hdmimatrix` 0.8.0 retries a dropped connection once and raises an error, instead of returning an empty reply, if that fails too
- Switching the matrix on now waits for it to boot before polling it, so the power switch no longer flips back to off and the output selects and switches appear straight away
- A device detail the matrix reports in an unexpected format no longer stops the integration from loading; that detail shows as "Unknown" instead
- The same device can no longer be added twice under different spellings of its host (e.g. `Matrix.local` and `matrix.local`), which gave both entries clashing entity IDs
- Switching the matrix power or HdBT power off and back on within 10 seconds now shows the new state straight away, instead of up to 10 seconds later
- The output selects, output switches and HdBT switch now show as unavailable while the matrix cannot be reached, instead of showing their last state as if it were current
- A host entered with a space before or after it (e.g. pasted with the address) is now accepted, instead of failing to connect


## [1.0.0] - 2026-03-04
### Added
- Add install buttons to README.md
- Prevent duplicate configuration entries for the same device IP and port
- Port field added to config flow with default of 4001
- Diagnostic sensors for device name, type, number of inputs, number of outputs, firmware version, and library version
- Input and output counts are now queried from the device directly
- HdBT power switch is hidden on models that do not support HdBT (e.g. HDMI Matrix)
- All controls become unavailable when the main power switch is turned off

### Removed
- Removed `SUPPORTED_MODELS` — any AVGear Matrix device that responds is now supported
- Firmware and library versions removed from the device `sw_version` field in favour of dedicated diagnostic sensors

### Changed
- Config entry title changed from raw IP address to `AVGear Matrix (IP:port)` for clarity
- ⚠️ **Breaking**: Device name now includes a Crockford Base32 identifier derived from the IP and port (e.g. `AVGear Matrix 3GX00BH0`) to ensure unique entity IDs when multiple devices are configured. Existing scripts, automations, and dashboards referencing entity IDs will need to be updated.

### Fixed
- Power switch briefly reverts to previous state after toggling — fixed with optimistic state update

## [0.4.0] - 2026-03-03
### Added
- Per-output power switches to turn individual outputs on and off independently
- Device configuration URL link in HA device page (opens `http://<host>`)
- Upgrade `hdmimatrix` library to `v0.6.0`

### Changed
- Moved all controls from Configuration section to Controls section in HA device page

### Fixed
- Device model field was showing routing status messages mixed in from `get_device_type()` — now uses device name only
- Blocking filesystem call (`pkg_version`) inside the async event loop — now runs in executor
- Concurrent matrix access causing `read() called while another coroutine is already waiting` — serialised with `asyncio.Lock`


## [0.3.0] - 2026-03-02
### Added
- Power switch entity that shows current power state using `is_powered_on()` and allows toggling power on/off
- Upgrade `hdmimatrix` library to `v0.5.0`
- Added power switch for HdBT power

### Removed
- Removed old momentary buttons now that we are using power switch


## [0.2.0] - 2026-02-25
### Added
- Upgrade `hdmimatrix` library to `v0.2.0`
- Added lookup of supported models to control inputs and outputs
- Use a single device_info entity instead of repeating it in button.py and select.py

### Fixed
- Cleaned up logging levels


## [0.1.1] - 2026-02-08
### Added
- Upgrade `hdmimatrix` library to `v0.1.0`
- Update the documentation page to point to github

## [0.1.0] - 2025-10-13
### Added
- Call power_on before trying to validate the connection
- Translations for spanish and french. 

### Changed
- Cleaned up the label handling between button and select to be consistent and log more cleanly	
- Simplified the naming of the AVGear Device to be AVGear Matrix and put the name and type in the model.	

### Removed
- Unused `strings.json`	
- remove unused internal variable in coordinator init.	

## [0.0.8] - 2025-10-13
### Changed
- Another fix on the audit log consistency

## [0.0.7] - 2025-10-13
### Added
- Call power_on before trying to read status during initial setup

### Changed
- Make the audit log names consistently use the device name
- Upgrade `hdmimatrix` library to `v0.0.6`

## [0.0.6] - 2025-10-13
### Added
- Send a `output_on` command with every routing change to ensure that routing works reliably
 
### Changed
- Upgrade `hdmimatrix` library to `v0.0.5`

## [0.0.5] - 2025-10-11
### Added
- Set internal state directly when changing a routing instead of waiting for full update.

### Changed
- Centralised matrix operations to the coordinator so that only one hdmimatrix is initialised
- Upgrade `hdmimatrix` library to `v0.0.4`

### Removed
- Removed locking as it was already handled in underlying [hdmimatrix](https://github.com/marklynch/hdmimatrix) code


## [0.0.4] - 2025-10-09
### Changed
- Fixed bug introduced with asyncio locking in 0.0.3

## [0.0.3] - 2025-10-09
### Added
- Buttons for power on and power off

### Changed
- Use lazy variable evaluation for logging
- Improve stability by adding asyncio locking

## [0.0.2] - 2025-08-14
### Added
- Read and display name, model and version

## [0.0.1] - 2025-08-11
### Added
- Basic functionality working - integration loads and can switch matrix inputs and outputs.