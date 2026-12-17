"""Sensoren des Eastron SDM630."""

from __future__ import annotations

import logging

from homeassistant.components.sensor import SensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import merged_config, unique_id_for
from .const import CONF_DEVICE_ID, CONF_NAME_PREFIX, DEFAULT_NAME_PREFIX, DOMAIN
from .coordinator import SDM630ConfigEntry, SDM630Coordinator
from .registers import Register

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SDM630ConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    conf = merged_config(entry)

    target: dr.DeviceEntry | None = None
    if device_id := conf.get(CONF_DEVICE_ID):
        target = dr.async_get(hass).async_get(device_id)
        if target is None:
            _LOGGER.warning(
                "Zielgerät %s existiert nicht mehr - Sensoren werden dem eigenen "
                "Gerät „%s“ zugeordnet. Bitte in den Optionen neu wählen.",
                device_id,
                entry.title,
            )

    prefix = (conf.get(CONF_NAME_PREFIX) or DEFAULT_NAME_PREFIX).strip()
    async_add_entities(
        SDM630Sensor(coordinator, entry, reg, target, prefix)
        for reg in coordinator.registers
    )


class SDM630Sensor(CoordinatorEntity[SDM630Coordinator], SensorEntity):
    """Ein Messwert des Zählers."""

    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: SDM630Coordinator,
        entry: SDM630ConfigEntry,
        reg: Register,
        target: dr.DeviceEntry | None,
        prefix: str,
    ) -> None:
        super().__init__(coordinator)
        self._reg = reg
        self._attr_unique_id = unique_id_for(entry, reg.key)
        self._attr_native_unit_of_measurement = reg.unit
        self._attr_device_class = reg.device_class
        self._attr_state_class = reg.state_class

        if target is not None:
            # Am fremden Gerät (z. B. Wärmepumpe) hängen, ohne dass diese
            # Integration das Gerät "mitbesitzt". Das ist derselbe Mechanismus,
            # den HA-Helfer (Ableitung, Template, …) für ihre Gerätezuordnung nutzen.
            self.device_entry = target
            self._attr_name = f"{prefix} {reg.name}" if prefix else reg.name
        else:
            self._attr_name = reg.name
            self._attr_device_info = DeviceInfo(
                identifiers={(DOMAIN, entry.entry_id)},
                manufacturer="Eastron",
                model="SDM630",
                name=entry.title,
            )

    @property
    def available(self) -> bool:
        return super().available and self._reg.key in self.coordinator.data

    @property
    def native_value(self) -> float | int | None:
        value = self.coordinator.data.get(self._reg.key)
        if value is None:
            return None
        # Wie bei der YAML-Modbus-Integration (precision): gerundet speichern,
        # damit Recorder/InfluxDB keine float32-Artefakte (230.10000610) sehen.
        if self._reg.precision == 0:
            return int(round(value))
        return round(value, self._reg.precision)
