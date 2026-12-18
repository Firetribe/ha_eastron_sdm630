# Changelog

All notable changes to this project are documented in this file.
The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/).

## [0.1.2] - 2026-12-18

### Changed

- The meter's slave ID (Modbus address) is now entered in a number field instead of a slider,
  both during setup and in the options.

## [0.1.1] - 2026-12-17

### Changed

- The meter is now read through Home Assistant's own Modbus connections (`async_get_unit`):
  it appears under *Settings → Connectivity → Modbus*, and integrations using the same gateway
  share one connection. The built-in Modbus client was removed.
- Requires Home Assistant 2026.11 or newer.
- Setup and options show a clear error if the gateway is already used with a different protocol.

### Fixed

- Taking over an old YAML sensor's entity ID failed when the integration's entity already
  existed (e.g. via *Options → Take over old YAML sensors*): Home Assistant restored the entity's
  previous ID. The existing entity is now renamed instead.
- Removed use of device registry calls deprecated in Home Assistant 2026.11.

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

[0.1.2]: https://github.com/Firetribe/ha_eastron_sdm630/releases/tag/v0.1.2
[0.1.1]: https://github.com/Firetribe/ha_eastron_sdm630/releases/tag/v0.1.1
[0.1.0]: https://github.com/Firetribe/ha_eastron_sdm630/releases/tag/v0.1.0
