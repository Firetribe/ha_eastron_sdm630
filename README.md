# Eastron SDM for Home Assistant

Custom integration for the Eastron SDM630 energy meter via **Modbus TCP** or **Modbus RTU over TCP**
(RS485 gateway). Everything is set up in the UI: connection, measured values, scan interval and
device assignment. No YAML required.

## Features

- Config flow: host, port, protocol, slave ID, timeout and delay after connecting (same as `delay`
  in the YAML modbus configuration). A test read is performed during setup.
- 53 SDM630 values to choose from (voltages, currents, active/apparent/reactive power, power factor,
  frequency, THD, total and per-phase energy counters).
- Selected registers are bundled into as few requests as possible (default selection: **one**
  request per cycle).
- **Device assignment**: sensors can be attached to an existing device, e.g. a heat pump from the
  Luxtronik integration. Without a selection, a separate device (model SDM630) is created.
- **Take over old YAML sensors**: the new entity gets exactly the entity ID of the previous YAML
  sensor, so history, long-term statistics, the energy dashboard and InfluxDB continue seamlessly.
- Options (cog wheel on the integration): values/interval, device assignment, connection, take over
  old sensors. Every change reloads the integration.
- Plausibility filter: NaN/Inf values are discarded, energy counters must not decrease or jump by
  more than 1000 kWh (typical SDM read glitches such as "0 kWh" therefore don't end up in the
  statistics). If a lower value persists for 10 polls (meter replacement), it is accepted.
- Uses Home Assistant's own Modbus connections: the meter shows up under *Settings →
  Connectivity → Modbus*, and other integrations talking to the same gateway share one connection
  instead of opening their own.
- Own icon in light and dark variants (`custom_components/eastron_sdm630/brand/`, shown from Home
  Assistant 2026.3 on; SVG sources in `assets/`).
- Fully translated (English, German): setup dialogs and entity names follow the language of your
  Home Assistant instance, e.g. "L1 voltage" / "L1 Spannung".

## Requirements

Home Assistant **2026.11** or newer (shared Modbus connections and the Connectivity → Modbus
overview). Version 0.1.0 still works on older releases.

## Installation

**HACS:** In HACS open *⋮ → Custom repositories* (top right), add
`https://github.com/Firetribe/ha_eastron_sdm630` with type **Integration**, then download
"Eastron SDM" and restart Home Assistant.

**Manual:** Copy the folder `custom_components/eastron_sdm630` to `/config/custom_components/`,
restart Home Assistant, then go to *Settings → Devices & services → Add integration →
"Eastron SDM"*.

## Migrating from a YAML configuration (keeping history)

The order matters, otherwise YAML and the integration briefly provide the same values in parallel:

1. Note the entity IDs your YAML sensors currently have (Settings → Entities, filter "Modbus").
   Register mapping of the default selection:

   | Register | Value in this integration |
   |----------|---------------------------|
   | `0x0000` / `0x0002` / `0x0004` | L1/L2/L3 voltage |
   | `0x0006` / `0x0008` / `0x000A` | L1/L2/L3 current |
   | `0x000C` / `0x000E` / `0x0010` | L1/L2/L3 power |
   | `0x0030` | Current sum |
   | `0x0034` | Total power |
   | `0x0046` | Frequency |
   | `0x0048` | Total import |

2. Remove the SDM630 sensors from your YAML configuration (e.g. move the package file out of the
   packages folder) and **restart** Home Assistant. The old sensors now show up as "no longer
   provided"; their registry entries and history remain.
3. Add the integration. In the last step, **"Take over old YAML sensors"**, pick the old sensor for
   each value. The dialog refuses as long as an old sensor is still active.
4. Done: the old registry entries are deleted and the new sensors receive their entity IDs.
   Recorder includes, InfluxDB, the energy dashboard, automations and dashboards keep working
   unchanged.

The takeover is also available later via *Options → Take over old YAML sensors*. In that case the
new entities already exist under their own IDs; their short history under those IDs is left behind
as orphaned data (removed after `purge_keep_days`). It is therefore best to take over the sensors
during the initial setup.

What changes is the **display name** (e.g. "Heat pump Energy meter Total import" instead of
"WP Total Consumption"). In InfluxDB this changes the `friendly_name` tag; the measurement
(`entity_id`) stays the same.

## Device assignment: how it works and its limits

The sensors are attached to the chosen device via the entity's `device_entry`. This is the same
mechanism Home Assistant's own helpers (derivative, integral, template, …) use.

- The integration does **not** become a co-owner of the foreign device (the device does not get a
  second config entry). Removing this integration leaves the heat pump untouched; removing the
  heat pump's integration does not leave a "ghost device" behind.
- The device name becomes part of new entity IDs: device "Heat pump" plus the name prefix
  (configurable, default "Energy meter" or "Stromzähler" depending on the HA language, empty for
  none) results in e.g. `sensor.heat_pump_energy_meter_l1_voltage`. Like all HA entity IDs, they
  are generated in the instance's language.
  Such IDs are matched by recorder globs like `*.heat_pump_*`. Taken-over IDs stay exactly as they
  were.
- If the target device is deleted or recreated (new device ID, e.g. after reinstalling the heat
  pump's integration), the sensors fall back to their own device on the next start (warning in the
  log). Reassign them in the options; entity IDs don't change.
- On the target device's page the meter values appear together with its own sensors. Manufacturer
  and model shown are those of the target device; the SDM630 origin is visible from the integration
  of each entity.
- One scan interval for all values. With the default selection this is a single request per cycle
  anyway.
- A direct USB-RS485 connection (serial port) is not supported, only TCP gateways.

## Development

Tests run with `pytest-homeassistant-custom-component` against a simulated SDM630 (Python 3.14):

```bash
python3.14 -m venv .venv && . .venv/bin/activate
pip install -r requirements_test.txt
pytest
```

GitHub Actions runs *hassfest*, the HACS validation and the tests on every push.
