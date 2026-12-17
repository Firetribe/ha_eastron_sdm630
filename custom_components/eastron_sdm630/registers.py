"""Registerkatalog des Eastron SDM630 (Input-Register, Funktionscode 04, float32).

Quelle: Eastron "SDM630 Modbus Protocol" (V1.x / V2). Alle Werte sind
IEEE-754 float32, Big Endian, High-Word zuerst. Adressen sind 0-basiert
(Register 30001 = Adresse 0x0000).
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
    """Beschreibung eines Messwerts."""

    key: str
    address: int
    name: str
    unit: str | None
    device_class: SensorDeviceClass | None
    state_class: SensorStateClass | None
    precision: int
    default: bool = False
    # Zählerstände dürfen nie sinken; Ausreißer nach unten werden verworfen.
    counter: bool = False

    @property
    def label(self) -> str:
        """Anzeige im Auswahl-Dialog."""
        return f"{self.name} ({self.unit or '-'}, 0x{self.address:04X})"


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
    # Spannungen
    Register("l1_voltage", 0x0000, "L1 Spannung", V, _V, MEAS, 1, True),
    Register("l2_voltage", 0x0002, "L2 Spannung", V, _V, MEAS, 1, True),
    Register("l3_voltage", 0x0004, "L3 Spannung", V, _V, MEAS, 1, True),
    # Ströme
    Register("l1_current", 0x0006, "L1 Strom", A, _A, MEAS, 2, True),
    Register("l2_current", 0x0008, "L2 Strom", A, _A, MEAS, 2, True),
    Register("l3_current", 0x000A, "L3 Strom", A, _A, MEAS, 2, True),
    # Wirkleistung
    Register("l1_power", 0x000C, "L1 Leistung", W, _P, MEAS, 0, True),
    Register("l2_power", 0x000E, "L2 Leistung", W, _P, MEAS, 0, True),
    Register("l3_power", 0x0010, "L3 Leistung", W, _P, MEAS, 0, True),
    # Scheinleistung
    Register("l1_apparent_power", 0x0012, "L1 Scheinleistung", VA, _S, MEAS, 0),
    Register("l2_apparent_power", 0x0014, "L2 Scheinleistung", VA, _S, MEAS, 0),
    Register("l3_apparent_power", 0x0016, "L3 Scheinleistung", VA, _S, MEAS, 0),
    # Blindleistung
    Register("l1_reactive_power", 0x0018, "L1 Blindleistung", VAR, _Q, MEAS, 0),
    Register("l2_reactive_power", 0x001A, "L2 Blindleistung", VAR, _Q, MEAS, 0),
    Register("l3_reactive_power", 0x001C, "L3 Blindleistung", VAR, _Q, MEAS, 0),
    # Leistungsfaktor (SDM liefert -1..1, HA erwartet ohne Einheit ebenfalls -1..1)
    Register("l1_power_factor", 0x001E, "L1 Leistungsfaktor", None, _PF, MEAS, 2),
    Register("l2_power_factor", 0x0020, "L2 Leistungsfaktor", None, _PF, MEAS, 2),
    Register("l3_power_factor", 0x0022, "L3 Leistungsfaktor", None, _PF, MEAS, 2),
    Register("l1_phase_angle", 0x0024, "L1 Phasenwinkel", "°", None, MEAS, 1),
    Register("l2_phase_angle", 0x0026, "L2 Phasenwinkel", "°", None, MEAS, 1),
    Register("l3_phase_angle", 0x0028, "L3 Phasenwinkel", "°", None, MEAS, 1),
    # Summen / Mittelwerte
    Register("avg_voltage", 0x002A, "Spannung Mittelwert L-N", V, _V, MEAS, 1),
    Register("avg_current", 0x002E, "Strom Mittelwert", A, _A, MEAS, 2),
    Register("sum_current", 0x0030, "Strom Summe", A, _A, MEAS, 2, True),
    Register("total_power", 0x0034, "Leistung gesamt", W, _P, MEAS, 0, True),
    Register("total_apparent_power", 0x0038, "Scheinleistung gesamt", VA, _S, MEAS, 0),
    Register("total_reactive_power", 0x003C, "Blindleistung gesamt", VAR, _Q, MEAS, 0),
    Register("total_power_factor", 0x003E, "Leistungsfaktor gesamt", None, _PF, MEAS, 2),
    Register("total_phase_angle", 0x0042, "Phasenwinkel gesamt", "°", None, MEAS, 1),
    Register("frequency", 0x0046, "Frequenz", HZ, _F, MEAS, 2, True),
    # Energiezähler
    Register("import_energy", 0x0048, "Bezug gesamt", KWH, _E, TOTAL_INC, 2, True, True),
    Register("export_energy", 0x004A, "Einspeisung gesamt", KWH, _E, TOTAL_INC, 2, False, True),
    Register("import_reactive_energy", 0x004C, "Blindenergie Bezug", KVARH, _QE, TOTAL_INC, 2, False, True),
    Register("export_reactive_energy", 0x004E, "Blindenergie Einspeisung", KVARH, _QE, TOTAL_INC, 2, False, True),
    Register("total_power_demand", 0x0054, "Leistung Bedarf (Demand)", W, _P, MEAS, 0),
    Register("max_power_demand", 0x0056, "Leistung Bedarf max.", W, _P, MEAS, 0),
    # Außenleiterspannungen
    Register("l1_l2_voltage", 0x00C8, "L1-L2 Spannung", V, _V, MEAS, 1),
    Register("l2_l3_voltage", 0x00CA, "L2-L3 Spannung", V, _V, MEAS, 1),
    Register("l3_l1_voltage", 0x00CC, "L3-L1 Spannung", V, _V, MEAS, 1),
    Register("neutral_current", 0x00E0, "N Strom", A, _A, MEAS, 2),
    # Oberschwingungen
    Register("l1_voltage_thd", 0x00EA, "L1 Spannung THD", PERCENTAGE, None, MEAS, 1),
    Register("l2_voltage_thd", 0x00EC, "L2 Spannung THD", PERCENTAGE, None, MEAS, 1),
    Register("l3_voltage_thd", 0x00EE, "L3 Spannung THD", PERCENTAGE, None, MEAS, 1),
    Register("l1_current_thd", 0x00F0, "L1 Strom THD", PERCENTAGE, None, MEAS, 1),
    Register("l2_current_thd", 0x00F2, "L2 Strom THD", PERCENTAGE, None, MEAS, 1),
    Register("l3_current_thd", 0x00F4, "L3 Strom THD", PERCENTAGE, None, MEAS, 1),
    # Summen- und Phasenzähler
    Register("total_energy", 0x0156, "Energie gesamt (Bezug+Einspeisung)", KWH, _E, TOTAL_INC, 2, False, True),
    Register("l1_import_energy", 0x015A, "L1 Bezug", KWH, _E, TOTAL_INC, 2, False, True),
    Register("l2_import_energy", 0x015C, "L2 Bezug", KWH, _E, TOTAL_INC, 2, False, True),
    Register("l3_import_energy", 0x015E, "L3 Bezug", KWH, _E, TOTAL_INC, 2, False, True),
    Register("l1_export_energy", 0x0160, "L1 Einspeisung", KWH, _E, TOTAL_INC, 2, False, True),
    Register("l2_export_energy", 0x0162, "L2 Einspeisung", KWH, _E, TOTAL_INC, 2, False, True),
    Register("l3_export_energy", 0x0164, "L3 Einspeisung", KWH, _E, TOTAL_INC, 2, False, True),
)

REGISTERS_BY_KEY: dict[str, Register] = {r.key: r for r in REGISTERS}
DEFAULT_REGISTER_KEYS: list[str] = [r.key for r in REGISTERS if r.default]


def build_read_blocks(
    registers: list[Register], max_count: int, max_gap: int
) -> list[tuple[int, int, list[Register]]]:
    """Fasst Register zu möglichst wenigen Leseanfragen zusammen.

    Liefert Tupel (Startadresse, Anzahl Register, enthaltene Register).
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
