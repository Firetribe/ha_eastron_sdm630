from custom_components.eastron_sdm630.const import PROTOCOL_RTU_OVER_TCP, PROTOCOL_TCP
from custom_components.eastron_sdm630.modbus import (
    ModbusClient,
    ModbusExceptionResponse,
    decode_float32,
)
from custom_components.eastron_sdm630.registers import (
    REGISTERS,
    REGISTERS_BY_KEY,
    DEFAULT_REGISTER_KEYS,
    build_read_blocks,
)
import pytest

from .conftest import DEFAULT_VALUES, FakeSDM630


def test_blocks_default_selection():
    regs = [REGISTERS_BY_KEY[k] for k in DEFAULT_REGISTER_KEYS]
    blocks = build_read_blocks(regs, 80, 40)
    # 0x0000..0x0049 passt in eine Anfrage
    assert [(s, c) for s, c, _ in blocks] == [(0x0000, 0x004A)]


def test_blocks_all_respect_limit():
    blocks = build_read_blocks(list(REGISTERS), 80, 40)
    assert all(c <= 80 for _, c, _ in blocks)
    assert sum(len(m) for *_, m in blocks) == len(REGISTERS)
    assert len(blocks) <= 6


def test_unique_addresses():
    assert len({r.address for r in REGISTERS}) == len(REGISTERS)
    assert len({r.name for r in REGISTERS}) == len(REGISTERS)


@pytest.mark.parametrize("rtu", [False, True])
async def test_client_reads(rtu):
    meter = FakeSDM630(DEFAULT_VALUES, slave=3, rtu=rtu)
    await meter.start()
    client = ModbusClient("127.0.0.1", meter.port, PROTOCOL_RTU_OVER_TCP if rtu else PROTOCOL_TCP, 2)
    try:
        raw = await client.read_input_registers(3, 0, 0x4A)
        assert round(decode_float32(raw, 0), 1) == 230.1
        assert round(decode_float32(raw, 0x48), 2) == 12345.67
        with pytest.raises(ModbusExceptionResponse):
            await client.read_input_registers(3, 0, 100)
        # Verbindung bleibt nach Exception nutzbar
        raw = await client.read_input_registers(3, 0x46, 2)
        assert round(decode_float32(raw, 0), 2) == 50.01
    finally:
        await client.close()
        await meter.stop()
