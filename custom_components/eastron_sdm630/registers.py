"""Register catalog of the Eastron SDM630 (input registers, function code 04, float32).

Source: Eastron "SDM630 Modbus Protocol" (V1.x / V2). All values are
IEEE-754 float32, big endian, high word first. Addresses are 0-based
(register 30001 = address 0x0000).

Entity names live in translations/*.json (entity.sensor.<key>.name) and are
shown in Home Assistant's configured language.
"""

from __future__ import annotations

from dataclasses import dataclass

from homeassistant.components.sensor import SensorDeviceClass, SensorStateClass
from homeassistant.const import (
    PERCENTAGE,
    UnitOfApparentPower,
    UnitOfElectricCurrent,
    UnitOfElectricPotential,
    UnitOfEnergy,
    UnitOfFrequency,
    UnitOfPower,
    UnitOfReactiveEnergy,
    UnitOfReactivePower,
)

V = UnitOfElectricPotential.VOLT
A = UnitOfElectricCurrent.AMPERE
W = UnitOfPower.WATT
VA = UnitOfApparentPower.VOLT_AMPERE
VAR = UnitOfReactivePower.VOLT_AMPERE_REACTIVE
KWH = UnitOfEnergy.KILO_WATT_HOUR
KVARH = UnitOfReactiveEnergy.KILO_VOLT_AMPERE_REACTIVE_HOUR
HZ = UnitOfFrequency.HERTZ

MEAS = SensorStateClass.MEASUREMENT
TOTAL_INC = SensorStateClass.TOTAL_INCREASING


@dataclass(frozen=True, slots=True)
class Register:
    """Description of a measured value. `key` doubles as translation key."""

    key: str
    address: int
    unit: str | None
    device_class: SensorDeviceClass | None
    state_class: SensorStateClass | None
    precision: int
    default: bool = False
    # Energy counters must never decrease; downward outliers are discarded.
    counter: bool = False


_V = SensorDeviceClass.VOLTAGE
_A = SensorDeviceClass.CURRENT
_P = SensorDeviceClass.POWER
_S = SensorDeviceClass.APPARENT_POWER
_Q = SensorDeviceClass.REACTIVE_POWER
_PF = SensorDeviceClass.POWER_FACTOR
_E = SensorDeviceClass.ENERGY
_QE = SensorDeviceClass.REACTIVE_ENERGY
_F = SensorDeviceClass.FREQUENCY

REGISTERS: tuple[Register, ...] = (
    # Voltages
    Register("l1_voltage", 0x0000, V, _V, MEAS, 1, True),
    Register("l2_voltage", 0x0002, V, _V, MEAS, 1, True),
    Register("l3_voltage", 0x0004, V, _V, MEAS, 1, True),
    # Currents
    Register("l1_current", 0x0006, A, _A, MEAS, 2, True),
    Register("l2_current", 0x0008, A, _A, MEAS, 2, True),
    Register("l3_current", 0x000A, A, _A, MEAS, 2, True),
    # Active power
    Register("l1_power", 0x000C, W, _P, MEAS, 0, True),
    Register("l2_power", 0x000E, W, _P, MEAS, 0, True),
    Register("l3_power", 0x0010, W, _P, MEAS, 0, True),
    # Apparent power
    Register("l1_apparent_power", 0x0012, VA, _S, MEAS, 0),
    Register("l2_apparent_power", 0x0014, VA, _S, MEAS, 0),
    Register("l3_apparent_power", 0x0016, VA, _S, MEAS, 0),
    # Reactive power
    Register("l1_reactive_power", 0x0018, VAR, _Q, MEAS, 0),
    Register("l2_reactive_power", 0x001A, VAR, _Q, MEAS, 0),
    Register("l3_reactive_power", 0x001C, VAR, _Q, MEAS, 0),
    # Power factor (SDM returns -1..1, HA expects -1..1 without a unit as well)
    Register("l1_power_factor", 0x001E, None, _PF, MEAS, 2),
    Register("l2_power_factor", 0x0020, None, _PF, MEAS, 2),
    Register("l3_power_factor", 0x0022, None, _PF, MEAS, 2),
    Register("l1_phase_angle", 0x0024, "°", None, MEAS, 1),
    Register("l2_phase_angle", 0x0026, "°", None, MEAS, 1),
    Register("l3_phase_angle", 0x0028, "°", None, MEAS, 1),
    # Sums / averages
    Register("avg_voltage", 0x002A, V, _V, MEAS, 1),
    Register("avg_current", 0x002E, A, _A, MEAS, 2),
    Register("sum_current", 0x0030, A, _A, MEAS, 2, True),
    Register("total_power", 0x0034, W, _P, MEAS, 0, True),
    Register("total_apparent_power", 0x0038, VA, _S, MEAS, 0),
    Register("total_reactive_power", 0x003C, VAR, _Q, MEAS, 0),
    Register("total_power_factor", 0x003E, None, _PF, MEAS, 2),
    Register("total_phase_angle", 0x0042, "°", None, MEAS, 1),
    Register("frequency", 0x0046, HZ, _F, MEAS, 2, True),
    # Energy counters
    Register("import_energy", 0x0048, KWH, _E, TOTAL_INC, 2, True, True),
    Register("export_energy", 0x004A, KWH, _E, TOTAL_INC, 2, False, True),
    Register("import_reactive_energy", 0x004C, KVARH, _QE, TOTAL_INC, 2, False, True),
    Register("export_reactive_energy", 0x004E, KVARH, _QE, TOTAL_INC, 2, False, True),
    Register("total_power_demand", 0x0054, W, _P, MEAS, 0),
    Register("max_power_demand", 0x0056, W, _P, MEAS, 0),
    # Line-to-line voltages
    Register("l1_l2_voltage", 0x00C8, V, _V, MEAS, 1),
    Register("l2_l3_voltage", 0x00CA, V, _V, MEAS, 1),
    Register("l3_l1_voltage", 0x00CC, V, _V, MEAS, 1),
    Register("neutral_current", 0x00E0, A, _A, MEAS, 2),
    # Harmonic distortion
    Register("l1_voltage_thd", 0x00EA, PERCENTAGE, None, MEAS, 1),
    Register("l2_voltage_thd", 0x00EC, PERCENTAGE, None, MEAS, 1),
    Register("l3_voltage_thd", 0x00EE, PERCENTAGE, None, MEAS, 1),
    Register("l1_current_thd", 0x00F0, PERCENTAGE, None, MEAS, 1),
    Register("l2_current_thd", 0x00F2, PERCENTAGE, None, MEAS, 1),
    Register("l3_current_thd", 0x00F4, PERCENTAGE, None, MEAS, 1),
    # Total and per-phase counters
    Register("total_energy", 0x0156, KWH, _E, TOTAL_INC, 2, False, True),
    Register("l1_import_energy", 0x015A, KWH, _E, TOTAL_INC, 2, False, True),
    Register("l2_import_energy", 0x015C, KWH, _E, TOTAL_INC, 2, False, True),
    Register("l3_import_energy", 0x015E, KWH, _E, TOTAL_INC, 2, False, True),
    Register("l1_export_energy", 0x0160, KWH, _E, TOTAL_INC, 2, False, True),
    Register("l2_export_energy", 0x0162, KWH, _E, TOTAL_INC, 2, False, True),
    Register("l3_export_energy", 0x0164, KWH, _E, TOTAL_INC, 2, False, True),
)

REGISTERS_BY_KEY: dict[str, Register] = {r.key: r for r in REGISTERS}
DEFAULT_REGISTER_KEYS: list[str] = [r.key for r in REGISTERS if r.default]


def build_read_blocks(
    registers: list[Register], max_count: int, max_gap: int
) -> list[tuple[int, int, list[Register]]]:
    """Group registers into as few read requests as possible.

    Returns tuples (start address, register count, contained registers).
    """
    blocks: list[tuple[int, int, list[Register]]] = []
    start = end = -1
    members: list[Register] = []
    for reg in sorted(registers, key=lambda r: r.address):
        reg_end = reg.address + 2
        if members and (
            reg.address - end <= max_gap and reg_end - start <= max_count
        ):
            end = max(end, reg_end)
            members.append(reg)
            continue
        if members:
            blocks.append((start, end - start, members))
        start, end, members = reg.address, reg_end, [reg]
    if members:
        blocks.append((start, end - start, members))
    return blocks
