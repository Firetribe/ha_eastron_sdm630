"""Zyklisches Auslesen des Zählers."""

from __future__ import annotations

import asyncio
from datetime import timedelta
import logging
import math

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import (
    DOMAIN,
    INTER_REQUEST_DELAY,
    MAX_GAP_REGISTERS,
    MAX_REGISTERS_PER_READ,
)
from .modbus import ModbusClient, ModbusError, decode_float32
from .registers import Register, build_read_blocks

_LOGGER = logging.getLogger(__name__)

# Plausibilitätsgrenze für Sprünge bei Zählerständen pro Abfrage.
MAX_COUNTER_JUMP_KWH = 1000.0
MAX_COUNTER_REJECTS = 10

type SDM630ConfigEntry = ConfigEntry[SDM630Coordinator]


class SDM630Coordinator(DataUpdateCoordinator[dict[str, float]]):
    """Liest alle ausgewählten Register in möglichst wenigen Anfragen."""

    config_entry: SDM630ConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        entry: SDM630ConfigEntry,
        client: ModbusClient,
        slave: int,
        registers: list[Register],
        scan_interval: int,
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN} {entry.title}",
            update_interval=timedelta(seconds=scan_interval),
        )
        self.client = client
        self.slave = slave
        self.registers = registers
        self._blocks = build_read_blocks(
            registers, MAX_REGISTERS_PER_READ, MAX_GAP_REGISTERS
        )
        self._last: dict[str, float] = {}
        self._rejects: dict[str, int] = {}

    async def _async_update_data(self) -> dict[str, float]:
        values: dict[str, float] = {}
        try:
            for index, (start, count, members) in enumerate(self._blocks):
                if index:
                    await asyncio.sleep(INTER_REQUEST_DELAY)
                raw = await self.client.read_input_registers(self.slave, start, count)
                for reg in members:
                    value = decode_float32(raw, reg.address - start)
                    if (checked := self._plausible(reg, value)) is not None:
                        values[reg.key] = checked
        except ModbusError as err:
            raise UpdateFailed(str(err)) from err
        self._last.update(values)
        return dict(self._last)

    def _plausible(self, reg: Register, value: float) -> float | None:
        if math.isnan(value) or math.isinf(value):
            _LOGGER.debug("%s: ungültiger Wert %s verworfen", reg.key, value)
            return self._last.get(reg.key)
        if reg.counter:
            last = self._last.get(reg.key)
            if value < 0:
                return last
            if last is not None and (
                value < last or value - last > MAX_COUNTER_JUMP_KWH
            ):
                # Bleibt der Wert dauerhaft so (z. B. Zählertausch), wird er
                # nach mehreren Abfragen in Folge übernommen.
                rejects = self._rejects.get(reg.key, 0) + 1
                self._rejects[reg.key] = rejects
                if rejects >= MAX_COUNTER_REJECTS:
                    self._rejects[reg.key] = 0
                    return value
                _LOGGER.warning(
                    "%s: unplausibler Zählerstand %s (zuletzt %s) verworfen",
                    reg.key,
                    value,
                    last,
                )
                return last
            self._rejects[reg.key] = 0
        return value
