"""Schlanker asynchroner Modbus-Client (nur Funktionscode 04).

Bewusst ohne pymodbus: Home Assistant bringt pymodbus für die eingebaute
Modbus-Integration in einer festen Version mit, und eine abweichende Version
in einer Custom-Integration führt zu Konflikten. Für das Lesen von Input-
Registern reichen wenige Zeilen.

Unterstützt:
- Modbus TCP (MBAP-Header)
- Modbus RTU over TCP (RTU-Rahmen mit CRC über eine TCP-Verbindung,
  z. B. transparente RS485-Gateways)
"""

from __future__ import annotations

import asyncio
import logging
import struct

from .const import PROTOCOL_RTU_OVER_TCP, PROTOCOL_TCP

_LOGGER = logging.getLogger(__name__)

FC_READ_INPUT_REGISTERS = 0x04

EXCEPTION_CODES = {
    1: "Illegal function",
    2: "Illegal data address",
    3: "Illegal data value",
    4: "Slave device failure",
    6: "Slave device busy",
    10: "Gateway path unavailable",
    11: "Gateway target device failed to respond",
}


class ModbusError(Exception):
    """Kommunikationsfehler."""


class ModbusExceptionResponse(ModbusError):
    """Das Gerät hat mit einer Modbus-Exception geantwortet."""


def crc16(data: bytes) -> int:
    """Modbus-RTU-CRC16."""
    crc = 0xFFFF
    for byte in data:
        crc ^= byte
        for _ in range(8):
            if crc & 1:
                crc = (crc >> 1) ^ 0xA001
            else:
                crc >>= 1
    return crc


def decode_float32(registers: list[int], offset: int) -> float:
    """Zwei 16-Bit-Register (High-Word zuerst) als float32 lesen."""
    raw = struct.pack(">HH", registers[offset], registers[offset + 1])
    return struct.unpack(">f", raw)[0]


class ModbusClient:
    """Eine dauerhafte TCP-Verbindung, Anfragen werden serialisiert."""

    def __init__(
        self,
        host: str,
        port: int,
        protocol: str = PROTOCOL_TCP,
        timeout: float = 5.0,
        connect_delay: float = 0.0,
    ) -> None:
        self._host = host
        self._port = port
        self._protocol = protocol
        self._timeout = timeout
        self._connect_delay = connect_delay
        self._reader: asyncio.StreamReader | None = None
        self._writer: asyncio.StreamWriter | None = None
        self._lock = asyncio.Lock()
        self._transaction_id = 0

    @property
    def connected(self) -> bool:
        return self._writer is not None and not self._writer.is_closing()

    async def _connect(self) -> None:
        try:
            self._reader, self._writer = await asyncio.wait_for(
                asyncio.open_connection(self._host, self._port), self._timeout
            )
        except (OSError, TimeoutError) as err:
            self._reader = self._writer = None
            raise ModbusError(
                f"Verbindung zu {self._host}:{self._port} fehlgeschlagen: {err!r}"
            ) from err
        _LOGGER.debug("Verbunden mit %s:%s", self._host, self._port)
        if self._connect_delay:
            await asyncio.sleep(self._connect_delay)

    async def close(self) -> None:
        async with self._lock:
            await self._close()

    async def _close(self) -> None:
        writer, self._reader, self._writer = self._writer, None, None
        if writer is not None:
            writer.close()
            try:
                await asyncio.wait_for(writer.wait_closed(), 2)
            except (OSError, TimeoutError):
                pass

    async def read_input_registers(
        self, slave: int, address: int, count: int
    ) -> list[int]:
        """Liest `count` Input-Register ab `address`."""
        async with self._lock:
            if not self.connected:
                await self._connect()
            try:
                return await asyncio.wait_for(
                    self._request(slave, address, count), self._timeout
                )
            except ModbusExceptionResponse:
                # Gerät hat geantwortet, Verbindung ist in Ordnung.
                raise
            except (OSError, TimeoutError, asyncio.IncompleteReadError, ModbusError) as err:
                await self._close()
                if isinstance(err, ModbusError):
                    raise
                raise ModbusError(
                    f"Lesefehler Slave {slave} Adresse 0x{address:04X}: {err!r}"
                ) from err

    async def _request(self, slave: int, address: int, count: int) -> list[int]:
        assert self._reader is not None and self._writer is not None
        pdu = struct.pack(">BHH", FC_READ_INPUT_REGISTERS, address, count)
        if self._protocol == PROTOCOL_RTU_OVER_TCP:
            return await self._request_rtu(slave, pdu, count)
        return await self._request_tcp(slave, pdu, count)

    async def _request_tcp(self, slave: int, pdu: bytes, count: int) -> list[int]:
        reader, writer = self._reader, self._writer
        assert reader is not None and writer is not None
        self._transaction_id = (self._transaction_id + 1) & 0xFFFF
        tid = self._transaction_id
        writer.write(struct.pack(">HHHB", tid, 0, len(pdu) + 1, slave) + pdu)
        await writer.drain()

        # Antworten mit falscher Transaktions-ID (z. B. verspätete) überspringen.
        for _ in range(5):
            header = await reader.readexactly(7)
            r_tid, r_proto, length, _unit = struct.unpack(">HHHB", header)
            if r_proto != 0 or length < 2 or length > 260:
                raise ModbusError(f"Ungültiger MBAP-Header: {header.hex()}")
            body = await reader.readexactly(length - 1)
            if r_tid != tid:
                _LOGGER.debug("Verwerfe Antwort mit TID %s (erwartet %s)", r_tid, tid)
                continue
            return self._parse_pdu(body, count)
        raise ModbusError("Keine passende Antwort erhalten")

    async def _request_rtu(self, slave: int, pdu: bytes, count: int) -> list[int]:
        reader, writer = self._reader, self._writer
        assert reader is not None and writer is not None
        frame = bytes([slave]) + pdu
        writer.write(frame + struct.pack("<H", crc16(frame)))
        await writer.drain()

        head = await reader.readexactly(3)
        r_slave, function, third = head
        if function & 0x80:
            rest = await reader.readexactly(2)
            self._check_crc(head + rest)
            raise ModbusExceptionResponse(_exception_text(third))
        rest = await reader.readexactly(third + 2)
        self._check_crc(head + rest)
        if r_slave != slave:
            raise ModbusError(f"Antwort von Slave {r_slave}, erwartet {slave}")
        return self._parse_pdu(head[1:] + rest[:-2], count)

    @staticmethod
    def _check_crc(frame: bytes) -> None:
        (received,) = struct.unpack("<H", frame[-2:])
        if crc16(frame[:-2]) != received:
            raise ModbusError("CRC-Fehler")

    @staticmethod
    def _parse_pdu(pdu: bytes, count: int) -> list[int]:
        function = pdu[0]
        if function & 0x80:
            raise ModbusExceptionResponse(_exception_text(pdu[1]))
        if function != FC_READ_INPUT_REGISTERS:
            raise ModbusError(f"Unerwarteter Funktionscode {function}")
        byte_count = pdu[1]
        if byte_count != count * 2 or len(pdu) < 2 + byte_count:
            raise ModbusError(
                f"Unerwartete Länge: {byte_count} Bytes statt {count * 2}"
            )
        return list(struct.unpack(f">{count}H", pdu[2 : 2 + byte_count]))


def _exception_text(code: int) -> str:
    return f"Modbus-Exception {code}: {EXCEPTION_CODES.get(code, 'unbekannt')}"
