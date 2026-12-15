# Gree Climate Cloud - Home Assistant Integration

Custom integration for Home Assistant that adds support for **cloud-only Gree devices** via the Gree+ app and cloud MQTT broker.

This integration is based on a fork of the [greeclimate](https://github.com/cmroche/greeclimate) library with added cloud support.

> **🚀 Quick Start**: New to this integration? Check out the [Quick Start Guide](QUICKSTART.md) to get up and running in 5 minutes!

## Features

- 🌐 **Cloud-only device support** - Works with Gree devices that only communicate via cloud
- 🔄 **Full climate control** - Temperature, mode, fan speed, swing modes
- �️ **Hot water heat pump support** - Control Gree WHIO / Hot Water Heat Pump devices
- 🎛️ **Additional switches** - Panel light, quiet mode, fresh air, XFan, health mode (AC/heat pump devices)
- 🔐 **Secure authentication** - Uses your existing Gree+ account credentials
- 🌍 **Multi-region support** - Works with all Gree Cloud regions

## Supported Devices

### Air Conditioners & Heat Pumps

Any Gree Smart air conditioner or heat pump working with the Gree+ app should be supported, including non-Gree branded devices such as:

- Trane
- Innova
- Cooper & Hunter
- Proklima
- Tadiran
- Heiwa
- Ekokai
- Lessar
- Tosot
- Wilfa
- Arthur Martin

### Hot Water Heat Pumps

- Gree WHIO (New Zealand)
- Gree Hot Water Heat Pump (Australia)

### Versati Air-to-Water Heat Pumps

Gree Versati devices reporting model ID `9300`, including Arthur Martin rebadges,
are supported through cloud MQTT. Other Versati model IDs are not covered.

See [SUPPORTED_DEVICES.md](SUPPORTED_DEVICES.md) for device classes, Wi-Fi module firmware and the models users have reported working, including air-to-water and swimming-pool heat pumps and multi-head / VRF systems.

## Installation

### HACS (Recommended)

1. Open HACS in Home Assistant
2. Go to "Integrations"
3. Click the three dots in the top right corner
4. Select "Custom repositories"
5. Add this repository URL: `https://github.com/davo22/homeassistant-gree-cloud`
6. Select category: "Integration"
7. Click "Add"
8. Search for "Gree Climate Cloud" and install
9. Restart Home Assistant

### Manual Installation

1. Copy the `custom_components/gree_cloud` folder to your Home Assistant's `custom_components` directory
2. Restart Home Assistant

## Configuration

1. Go to **Settings** → **Devices & Services**
2. Click **+ Add Integration**
3. Search for "Gree Climate Cloud"
4. Select your server region (e.g., Europe, North American, etc.)
5. Enter your Gree+ account credentials (username/email and password)
6. Click **Submit**

The integration will automatically discover all devices associated with your Gree+ account.

### Options: external temperature sensor

Older ducted and central units expose no indoor temperature over the protocol and show the setpoint as the current temperature. Open the integration's **Configure** dialog, pick the unit and choose any temperature sensor (a Zigbee thermometer, a thermostat's reading, …); its value is then shown as the climate entity's current temperature and follows the sensor live. Leave the field empty to go back to the unit's own reading. The chosen sensor is exposed as the `external_temperature_sensor` attribute.

## Available Entities

### Air Conditioner / Heat Pump — Climate Entity

Created for standard Gree air conditioner and heat pump devices:

- **HVAC Modes**: Off, Auto, Cool, Heat, Dry, Fan Only
- **Preset Modes**: None, Eco, Away (8°C mode), Boost (Turbo), Sleep
- **Fan Modes**: Auto, Low, Medium Low, Medium, Medium High, High
- **Swing Modes**: Off, Vertical, Horizontal, Both
- **Temperature Control**: Target temperature with 1° step

### Hot Water Heat Pump — Water Heater Entity

Created for Gree WHIO / Hot Water Heat Pump devices (auto-detected):

- **Operation Modes**: Heat Pump (normal), Performance (boost), Off
- **Temperature Control**: Target temperature 40–80°C with 1° step
- **Current Temperature**: Live tank water temperature
- **Sensors**: tank bottom, outdoor, discharge, outdoor coil and tank coil temperature, each only when the unit reports it
- **Binary sensors**: backup heater, outdoor fan, defrosting, pump, error (raw codes as attributes), disinfection enabled and running, holiday mode

### Swimming-Pool Heat Pump — Climate Entity

Created for Gree pool heat pumps (cloud model id `9302`, e.g. GRS-CP11Pd/NbA-K), auto-detected from the cloud record:

- **HVAC Modes**: Off, Heat, Cool, Auto (the unit's `Wmod`)
- **Target Temperature**: water setpoint in 0.5 °C steps, within the limits the unit reports (typically 15–40 °C heating, 10–40 °C cooling)
- **Current Temperature**: water inlet temperature; the outlet temperature, pump/compressor/defrost status and error code are attributes
- **Sensors**: water inlet and outlet temperature
- **Function select**: the Gree+ *Function* menu — Smart / Fast / ECO — independent of the operating mode
- **Binary sensors**: pump running, compressor running (both with the *running* device class, for operating-hour statistics) and defrosting

No air-conditioner switches or selects are created for these units. Protocol mapped in #48; reports from other pool models are welcome.

### Air-to-Water Heat Pump — Climate, Sensors and Controls

Created for Gree Versati model 9300 air-to-water heat pumps, including Arthur Martin rebadges (auto-detected):

- **HVAC Modes**: Off, Heat, Cool. Off switches the whole unit off, hot water included, like the power button in Gree+
- **Temperature Control**: Water target with 1° step; heating 20–60°C, cooling 5–25°C when supported
- **Current Temperature**: Outlet water temperature
- **Room thermostat**: a second thermostat on the room sensor and the room target (18–30°C), on units that report a room temperature
- **Hot water**: a water heater entity with the tank temperature and the hot water target (40–60°C, up to 80°C on a Versati 5), on units that report a tank temperature. On a Versati 5 its operation is Off, Heat pump or Fast hot water: Off takes hot water out of the unit's mode, the other two put it in, without or with Rapid; in Hot water mode, where the unit makes nothing else, Off switches the unit off and the other two switch it on again
- **Temperature Sensors**: Water inlet, water outlet and the optional water sensor; tank and room temperatures only when usable measurements are available; COP, today's energy use and the weather-dependent target on units that report them
- **Setpoint Controls**: Heating water, heating room (18–30°C), domestic hot water (40–60°C, up to 80°C on a Versati 5), and cooling water/room when supported; also exposed as sensors
- **Power**: global power switch and power-state binary sensor.
- **Functions**: switches for quiet mode, weather-dependent mode, disinfection and fast hot water (Silence, Compensation mode, Disinfect and Rapid in Gree+), on a Versati 5. Fast hot water is only offered while the mode includes hot water, weather-dependent mode not in Hot water mode
- **Operation Modes**: Heating, domestic hot water (DHW), combined heating/DHW, and cooling modes when supported, through a separate select entity and as presets on the thermostats

### Sensors (air conditioners)

Created only for values the unit actually reports:

- **Energy**: cumulative kWh, on units with a built-in meter (`ElcEn` 1)
- **Humidity**: room humidity, on units with a sensor
- **Compressor frequency** (diagnostic)
- **Outdoor temperature** and **compressor temperature** (diagnostic)

### Gree Versati sidebar panel

New accounts automatically get a read-only **Gree Versati** page when the
first supported air-to-water unit is recognised. Existing accounts can opt
in under **Settings → Devices & services → Gree Climate Cloud → Configure**.
Pick **Gree Versati · [device name]**. Each unit can be shown or hidden
independently. The panel appears at `/gree-versati` if that path is free.
It leaves user dashboards and their resources untouched.

Use the unit selector to switch between enabled pumps. Overview, Telemetry,
Heating, Hot water, Energy, Performance, Diagnostics and Insights adapt to
available entities. Telemetry uses the calendar report where available and
falls back to the pump's HA entities. Disable advanced telemetry to hide the
tab. This is a display preference, not an access restriction.

- Panel language follows the frontend (English or Greek, with English fallback).
- Optional room and outdoor sensors are display inputs only.
- Set **Electricity price source** per pump. **Disabled** (default) shows
  energy only. **Fixed price** takes a number per kWh, e.g. `0.13`.
  **Entity** uses a `sensor` or `input_number` in the HA currency per kWh
  (e.g. `EUR/kWh` or `€/kWh`). A unitless value is assumed to use that rate.
  Unavailable or incompatible prices hide estimates. Changing the price
  recalculates all displayed days at the current rate. Historical tariffs
  are not tracked. Missing days are excluded from totals.
- Temperature graphs and reported heater/defrost intervals use HA history.
  Energy uses calendar data and daily statistics where available.
- The panel ships with the integration. No separate Lovelace resource,
  external scripts or additional broker are required. The panel is removed
  when the last participating entry unloads.

### Switch Entities

Created for air conditioner and heat pump devices only (not hot water heat pumps):

- **Panel Light**: Control the front panel LED
- **Quiet Mode**: Enable/disable quiet operation
- **Fresh Air**: Enable/disable fresh air intake
- **XFan**: Enable/disable extra fan mode (helps dry coils)
- **Health Mode**: Enable/disable anion/health mode (disabled by default)
- **Beeper**: whether the unit beeps when it receives a command from Home Assistant. Off adds `Buzzer_ON_OFF=1` to every command; the setting lives in Home Assistant (the unit does not report it) and survives restarts. Found under the device's configuration section.

### Select Entities

- **Power limit**: compressor power limit, the "power reduce" setting of the Gree+ app (Off / A1 / A2). Only created for units that report the feature (`PowReduceType` non-zero).

## Cloud Regions

Select the appropriate region for your account:

- Australia
- China Mainland
- East South Asia
- Europe
- India
- Middle East
- North American
- Russia
- South American (also serves Latin America)

## How devices are reached

The Gree cloud has two ways of talking to a Wi-Fi module, and the integration picks one per device from the module's protocol version (the `ver` field of its cloud record, visible in the debug log at startup):

| Module protocol | Transport | Notes |
|---|---|---|
| `V3.2` and newer | MQTT broker (`mqtt-<region>.gree.com`) | Same path the Gree+ app uses for current firmware. |
| older (`V2.x`, `V1.x`) | Legacy TLS gateway | These modules never join the MQTT broker. The integration asks the cloud which gateway the device is attached to (`QueryOnline`) and sends each request over a short TLS connection, exactly like the app does. |

If a device that works in Gree+ never answers in Home Assistant (`Timeout waiting for state update` on every poll), check its `ver` in the debug log and open an issue with it.

## Known Limitations

- **Cloud polling**: The integration polls the cloud every 60 seconds for state updates. Local changes may take up to a minute to reflect in Home Assistant.
- **Internet required**: Devices must be connected to the internet and the Gree Cloud for this integration to work.
- **No local control**: This integration does not support local UDP communication. For local-only devices, use the official Gree integration.
- **Offline detection is poll-based**: a device that stops answering is marked unavailable after three failed polls (about three minutes), not instantly.

## Troubleshooting

### Login Failed

- Verify your Gree+ credentials are correct
- Ensure you selected the correct server region
- Check that your account has devices registered in the Gree+ app

### Devices Not Discovered

- Ensure devices are online in the Gree+ app
- Try reloading the integration
- Check Home Assistant logs for error messages

### Commands Not Working

- Check if device is online in Gree+ app
- Verify internet connectivity
- Look for timeout errors in logs
- Try reloading the integration

### State Updates Delayed

- This is normal - cloud polling occurs every 60 seconds
- For immediate feedback, check the Gree+ app
- Consider using local integration for local devices

### Enable Debug Logging

Add this to your `configuration.yaml`:

```yaml
logger:
  default: info
  logs:
    custom_components.gree_cloud: debug
    greeclimate_davo22: debug
```

## FAQ

### Q: What's the difference between this and the official Gree integration?

**A:** The official integration only works with devices that support local UDP communication. This cloud integration works with **cloud-only devices** that can only be controlled via the Gree Cloud MQTT broker. If your device works with the official integration, use that instead for better responsiveness.

### Q: Can I use both integrations at the same time?

**A:** Yes! You can use both integrations simultaneously. Use the official integration for local devices and this cloud integration for cloud-only devices.

### Q: How often does the integration update device state?

**A:** The integration polls the cloud every 60 seconds. Changes made in the Gree+ app or locally on the device will be reflected in Home Assistant within 1 minute.

### Q: Does this work offline?

**A:** No, this integration requires an active internet connection to communicate with the Gree Cloud servers.

### Q: Which cipher version should I use?

**A:** Currently, the integration defaults to CipherV1 (AES-128-ECB) which works with most devices. CipherV2 support is implemented but not yet exposed in the UI.

### Q: My device shows as unavailable

**A:** The device did not answer three status polls in a row. This can happen if:

- The device is offline or not connected to WiFi
- Your internet connection is unstable
- The Gree Cloud servers are experiencing issues
- The device was removed from your Gree+ account

Try power-cycling the device and ensuring it's connected in the Gree+ app.

### Q: Can I control multiple devices?

**A:** Yes! The integration automatically discovers all devices associated with your Gree+ account across all homes.

### Q: Does this support Fahrenheit?

**A:** Yes, the integration detects the temperature unit set on your device and displays temperatures accordingly.

## Credits

- Original [greeclimate](https://github.com/cmroche/greeclimate) library by @cmroche
- Cloud API implementation based on [gree-api-client](https://github.com/luc10/gree-api-client)
- Official Home Assistant [Gree integration](https://www.home-assistant.io/integrations/gree/)

## License

MIT License - see LICENSE file for details
