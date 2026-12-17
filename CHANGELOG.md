# Changelog

All notable changes to this project are documented in this file.
The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/).

## [0.1.0] - 2026-12-17

First public version.

### Added

- UI setup (config flow) for the Eastron SDM630 via Modbus TCP or Modbus RTU over TCP:
  host, port, protocol, slave ID, timeout and delay after connecting. A test read is done
  during setup.
- Selection of 53 measured values (voltages, currents, active/apparent/reactive power, power
  factor, phase angle, frequency, THD, total and per-phase energy counters) and a common scan
  interval. Selected registers are bundled into as few Modbus requests as possible.
- Optional assignment of all sensors to an existing device (e.g. a heat pump) without becoming
  a co-owner of that device; configurable name prefix for sensors on a foreign device.
- Takeover of entity IDs from old YAML modbus sensors, so history, long-term statistics, the
  energy dashboard and InfluxDB continue without a break.
- Options flow to change values, scan interval, device assignment and connection, and to take
  over old YAML sensors later.
- Plausibility filter: NaN/Inf values are discarded; energy counters must not decrease or jump
  by more than 1000 kWh (accepted after 10 consecutive polls, e.g. after a meter replacement).
- Built-in lightweight Modbus client (no pymodbus dependency, no version conflicts with Home
  Assistant's own Modbus integration).
- English and German translations for setup dialogs and entity names.
- Own icon in light and dark variants (shown from Home Assistant 2026.3 on).
- Tests with a simulated SDM630, GitHub Actions for hassfest, HACS validation and tests.

[0.1.0]: https://github.com/Firetribe/ha_eastron_sdm630/releases/tag/v0.1.0
