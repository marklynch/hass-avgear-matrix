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

* Follow the prompts.

## Features
* Supports any AVGear Matrix device
* Master power switch with all controls automatically disabled when powered off
* Route inputs to outputs via select entities per output (choosing an input also switches that output on, if it was off)
* Per-output power switches
* HdBT power switch (HDBaseT models only)
* Diagnostic sensors for device name, type, firmware version, library version, number of inputs, and number of outputs

