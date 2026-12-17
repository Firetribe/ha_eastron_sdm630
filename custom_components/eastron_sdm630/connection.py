"""Access to the meter through Home Assistant's shared Modbus connections.

Since Home Assistant 2026.9 the built-in `modbus` integration hands out
units on shared connections (`async_get_unit`). Integrations talking to the
same gateway share one connection, and since 2026.11 these connections are
listed under Settings → Connectivity → Modbus.
"""

from __future__ import annotations

import struct
from collections.abc import Mapping
from typing import Any

from homeassistant.const import CONF_HOST, CONF_PORT
from modbus_connection import ModbusSerialParams, ModbusTcpParams, ModbusUnit

from .const import (
    CONF_CONNECT_DELAY,
    CONF_PROTOCOL,
    CONF_TIMEOUT,
    DEFAULT_CONNECT_DELAY,
    DEFAULT_TIMEOUT,
    INTER_REQUEST_DELAY,
    PROTOCOL_RTU_OVER_TCP,
    PROTOCOL_TCP,
)


def modbus_params(conf: Mapping[str, Any]) -> ModbusTcpParams | ModbusSerialParams:
    """Link parameters for Home Assistant's Modbus integration."""
    host, port = conf[CONF_HOST], int(conf[CONF_PORT])
    if conf.get(CONF_PROTOCOL, PROTOCOL_TCP) == PROTOCOL_RTU_OVER_TCP:
        # RTU frames over a TCP socket are a serial link to modbus-connection.
        # Same form (and line speed) Home Assistant normalises to, so the
        # connection is shared with other integrations using this gateway.
        if ":" in host:
            host = f"[{host}]"
        return ModbusSerialParams(
            device=f"socket://{host}:{port}", framer="rtu", baudrate=115200
        )
    return ModbusTcpParams(host=host, port=port)


def configure_unit(unit: ModbusUnit, conf: Mapping[str, Any]) -> ModbusUnit:
    """Apply timeout, delay after connecting and message spacing to a unit."""
    unit.require_timeout(float(conf.get(CONF_TIMEOUT, DEFAULT_TIMEOUT)))
    delay = float(conf.get(CONF_CONNECT_DELAY, DEFAULT_CONNECT_DELAY))
    unit.require_connect_delay(delay or None)
    # RS485 gateways dislike back-to-back requests.
    unit.set_message_spacing(INTER_REQUEST_DELAY)
    return unit


def decode_float32(registers: list[int], offset: int) -> float:
    """Decode two 16-bit registers (high word first) as float32."""
    raw = struct.pack(">HH", registers[offset], registers[offset + 1])
    return struct.unpack(">f", raw)[0]
