"""Shared test fixtures: Modbus simulator of an SDM630."""

from __future__ import annotations

import asyncio
import struct

import pytest

pytest_plugins = ["pytest_homeassistant_custom_component"]


def crc16(data: bytes) -> int:
    """Modbus RTU CRC16."""
    crc = 0xFFFF
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = (crc >> 1) ^ 0xA001 if crc & 1 else crc >> 1
    return crc


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations, socket_enabled):
    # Allow real sockets on 127.0.0.1 for the Modbus simulator.
    yield


def _registers_from_values(values: dict[int, float]) -> dict[int, int]:
    regs: dict[int, int] = {}
    for addr, val in values.items():
        hi, lo = struct.unpack(">HH", struct.pack(">f", val))
        regs[addr], regs[addr + 1] = hi, lo
    return regs


class FakeSDM630:
    """Minimal Modbus server (TCP or RTU over TCP)."""

    def __init__(self, values: dict[int, float], slave: int = 1, rtu: bool = False) -> None:
        self.regs = _registers_from_values(values)
        self.slave = slave
        self.rtu = rtu
        self.requests: list[tuple[int, int]] = []
        self.server: asyncio.base_events.Server | None = None
        self.port = 0

    def set(self, addr: int, val: float) -> None:
        self.regs.update(_registers_from_values({addr: val}))

    def _answer(self, slave: int, fc: int, addr: int, count: int) -> bytes:
        self.requests.append((addr, count))
        if slave != self.slave or fc != 4 or count > 80:
            return bytes([fc | 0x80, 2])
        data = b"".join(struct.pack(">H", self.regs.get(a, 0)) for a in range(addr, addr + count))
        return bytes([fc, len(data)]) + data

    async def _handle(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            while True:
                if self.rtu:
                    frame = await reader.readexactly(8)
                    assert crc16(frame[:6]) == struct.unpack("<H", frame[6:])[0]
                    slave, fc, addr, count = struct.unpack(">BBHH", frame[:6])
                    pdu = self._answer(slave, fc, addr, count)
                    out = bytes([slave]) + pdu
                    writer.write(out + struct.pack("<H", crc16(out)))
                else:
                    header = await reader.readexactly(7)
                    tid, _p, length, slave = struct.unpack(">HHHB", header)
                    body = await reader.readexactly(length - 1)
                    fc, addr, count = struct.unpack(">BHH", body)
                    pdu = self._answer(slave, fc, addr, count)
                    writer.write(struct.pack(">HHHB", tid, 0, len(pdu) + 1, slave) + pdu)
                await writer.drain()
        except (asyncio.IncompleteReadError, ConnectionError):
            pass
        finally:
            writer.close()

    async def start(self) -> None:
        self.server = await asyncio.start_server(self._handle, "127.0.0.1", 0)
        self.port = self.server.sockets[0].getsockname()[1]

    async def stop(self) -> None:
        if self.server:
            self.server.close()
            self.server.close_clients()
            await self.server.wait_closed()


DEFAULT_VALUES = {
    0x0000: 230.1, 0x0002: 231.2, 0x0004: 229.9,
    0x0006: 1.23, 0x0008: 2.34, 0x000A: 3.45,
    0x000C: 280.0, 0x000E: 530.0, 0x0010: 790.0,
    0x0030: 7.02, 0x0034: 1600.0, 0x0046: 50.01,
    0x0048: 12345.67,
}


@pytest.fixture
async def fake_meter():
    meter = FakeSDM630(DEFAULT_VALUES)
    await meter.start()
    yield meter
    await meter.stop()
