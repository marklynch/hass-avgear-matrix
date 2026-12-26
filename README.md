# hass-avgear-matrix
Homeassistant integration for AVGear Matrix to allow control and routing of HDMI inputs.

It uses the [hdmimatrix python library](https://github.com/marklynch/hdmimatrix) to control the hdmi matrix.

## Install
Requires Home Assistant 2025.8.0 or newer.

### Home Assistant 2026.11 or newer: Marketplace
* Open this repository in the Marketplace:

[![Open your Home Assistant instance and open a repository inside the Marketplace.](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=marklynch&repository=hass-avgear-matrix&category=integration)

  Or add it by hand: go to **Settings** > **Marketplace**, select **Add from link**, enter `marklynch/hass-avgear-matrix` and select **Add**. The Marketplace asks you to connect your GitHub account the first time you add a repository this way.
* Install it, then restart Home Assistant.

### Home Assistant 2026.10 or older: HACS
* In HACS, add this repository as a custom repository:

[![Open your Home Assistant instance and open a repository inside the Home Assistant Community Store.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=marklynch&repository=hass-avgear-matrix&category=integration)

* Install it, then restart Home Assistant.

### Set up the integration
* Once installed, set up the integration:

[![Open your Home Assistant instance and start setting up a new integration.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=avgear_matrix)

* Follow the prompts. Setup asks for:
  * **Host**: the IP address or hostname of the matrix. Give it a fixed address (a DHCP reservation on your router) so it does not change.
  * **Port**: the TCP port the matrix listens on for control commands. This is 4001 unless it has been changed on the matrix.

  Setup switches the matrix on, so it can check that it answers.

To change the host or port later, for example after the matrix gets a new address, open the integration's entry under **Settings** > **Devices & services** and select **Reconfigure**. The device and its entities stay the same.

## Use cases
* Send any source (a TV box, games console or media player) to any screen in the house, from the dashboard or a voice assistant.
* Switch the TV in another room to the same source as the living room, so you can carry on watching.
* Switch the matrix, or single outputs, off at night or when nobody is home, and back on with the screens.

## Supported devices
The integration is developed and tested with the AVGear TMX44PRO AVK (4 inputs, 4 outputs). It accepts any matrix that answers AVGear's control protocol over the network, and creates as many controls as the number of inputs the matrix reports.

Matrices with more than 4 inputs or outputs are not supported yet: the controls are created, but routing works only between inputs 1 to 4 and outputs 1 to 4.

## Supported functions
Each matrix is one device with these entities:

| Entity | Type | What it does |
|---|---|---|
| Power | Switch | Switches the whole matrix on or off. While it is off, the other controls are unavailable. |
| Output 1 to N | Select | Chooses the input shown on that output. Choosing an input also switches the output on, if it was off. |
| Output 1 to N | Switch | Switches that output on or off. |
| HdBT Power | Switch | Switches power over HDBaseT to the receivers on or off. HDBaseT models only. |
| Name, Type, Firmware Version | Sensor (diagnostic) | Details the matrix reports about itself. |
| Inputs, Outputs, Library Version | Sensor (diagnostic) | The number of ports, and the version of the [hdmimatrix](https://github.com/marklynch/hdmimatrix) library in use. Disabled by default: enable them on the entity's settings if you need them. |

## Data updates
The integration asks the matrix for its state every 30 seconds. A change you make in Home Assistant shows straight away. A change made another way, such as with the matrix's buttons or remote control, shows at the next update.

While the matrix is off it answers only power commands, so each update just checks whether it has been switched on. If the matrix was off when Home Assistant started, its name, type and firmware show as unknown, and the output controls appear the first time it is found on.

## Examples
Show the living room's source on the kitchen TV (output 2) when the kitchen TV is switched on. Replace the entity IDs with your own: the device's ID is in its name, for example **AVGear Matrix VYX9YXSY**.

```yaml
automation:
  - alias: "Kitchen TV follows the living room"
    triggers:
      - trigger: state
        entity_id: media_player.kitchen_tv
        to: "on"
    actions:
      - action: select.select_option
        target:
          entity_id: select.avgear_matrix_vyx9yxsy_output_2
        data:
          option: "{{ states('select.avgear_matrix_vyx9yxsy_output_1') }}"
```

Switch the matrix off at midnight:

```yaml
automation:
  - alias: "Matrix off at night"
    triggers:
      - trigger: time
        at: "00:00:00"
    actions:
      - action: switch.turn_off
        target:
          entity_id: switch.avgear_matrix_vyx9yxsy_power
```

## Known limitations
* Routing works only between inputs 1 to 4 and outputs 1 to 4 (see [Supported devices](#supported-devices)).
* The matrix has no password or encryption: anyone on your network who can reach its port can control it.
* The matrix does not announce itself on the network, so it is not discovered automatically: add it by its address.
* Setup and reconfiguring switch the matrix on, to check that it answers.
* Inputs are shown by number, not by name.

## Troubleshooting
* **Setup fails with "Failed to connect"**: check that the host and port are right, and that Home Assistant can reach the matrix, for example that they are on the same network and no firewall blocks the port.
* **Setup fails with "The device did not respond like a supported AVGear matrix"**: the matrix answered but did not give its name. Wait for it to finish starting up and try again. If it keeps failing, it may not use AVGear's protocol.
* **The controls are unavailable**: either the matrix is switched off (use the Power switch), or Home Assistant cannot reach it, in which case the Power switch is unavailable too. Check its network connection; the controls come back at the next successful update.
* **The matrix got a new address**: use **Reconfigure** on the integration's entry (see [Set up the integration](#set-up-the-integration)).
* **Something else**: [download the diagnostics](https://www.home-assistant.io/docs/configuration/troubleshooting/#download-diagnostics) from the device page (the matrix's address is left out) and turn on debug logging from the integration's entry, then [open an issue](https://github.com/marklynch/hass-avgear-matrix/issues) with both.

## Remove the integration
This integration follows the standard way to remove an integration; no extra steps are needed.

1. Go to **Settings** > **Devices & services** and select **AVGear Matrix**.
2. Next to the matrix's entry, select the three dots menu, then **Delete**.

To remove the files as well, uninstall it from the Marketplace (or from HACS on older versions) and restart Home Assistant. The matrix is left in whatever state it was in.
