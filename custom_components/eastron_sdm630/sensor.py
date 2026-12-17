"""Sensors of the Eastron SDM630."""

from __future__ import annotations

import logging

from homeassistant.components.sensor import SensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import merged_config, unique_id_for
from .const import CONF_DEVICE_ID, CONF_NAME_PREFIX, DOMAIN, default_name_prefix
from .coordinator import EastronSDMConfigEntry, EastronSDMCoordinator
from .registers import Register

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: EastronSDMConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    conf = merged_config(entry)

    target: dr.DeviceEntry | None = None
    if device_id := conf.get(CONF_DEVICE_ID):
        target = dr.async_get(hass).async_get(device_id)
        if target is None:
            _LOGGER.warning(
                "Target device %s no longer exists - sensors are assigned to the "
                "integration's own device '%s'. Please select a device again in the options.",
                device_id,
                entry.title,
            )

    prefix = conf.get(CONF_NAME_PREFIX)
    if prefix is None:
        prefix = default_name_prefix(hass)
    prefix = prefix.strip()
    async_add_entities(
        EastronSDMSensor(coordinator, entry, reg, target, prefix)
        for reg in coordinator.registers
    )


class EastronSDMSensor(CoordinatorEntity[EastronSDMCoordinator], SensorEntity):
    """One measured value of the meter."""

    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: EastronSDMCoordinator,
        entry: EastronSDMConfigEntry,
        reg: Register,
        target: dr.DeviceEntry | None,
        prefix: str,
    ) -> None:
        super().__init__(coordinator)
        self._reg = reg
        self._attr_unique_id = unique_id_for(entry, reg.key)
        # Name comes from translations/<language>.json: "{prefix}L1 voltage".
        self._attr_translation_key = reg.key
        self._attr_native_unit_of_measurement = reg.unit
        self._attr_device_class = reg.device_class
        self._attr_state_class = reg.state_class

        if target is not None:
            # Attach to the foreign device (e.g. a heat pump) without this
            # integration becoming a co-owner of it. This is the same mechanism
            # HA helpers (derivative, template, ...) use for device linking.
            self.device_entry = target
            self._attr_translation_placeholders = {
                "prefix": f"{prefix} " if prefix else ""
            }
        else:
            self._attr_translation_placeholders = {"prefix": ""}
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
        # Like the YAML modbus integration (precision): store rounded values so
        # recorder/InfluxDB don't see float32 artifacts (230.10000610).
        if self._reg.precision == 0:
            return int(round(value))
        return round(value, self._reg.precision)
