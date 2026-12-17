"""Eastron SDM (SDM630) via Home Assistant's Modbus connections, configured in the UI."""

from __future__ import annotations

import logging

from homeassistant.components.modbus import async_get_unit
from homeassistant.const import CONF_SCAN_INTERVAL, Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryError, HomeAssistantError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er

from .connection import configure_unit, modbus_params
from .const import (
    CONF_DEVICE_ID,
    CONF_MIGRATE,
    CONF_REGISTERS,
    CONF_SLAVE,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
)
from .coordinator import EastronSDMConfigEntry, EastronSDMCoordinator
from .registers import DEFAULT_REGISTER_KEYS, REGISTERS_BY_KEY

_LOGGER = logging.getLogger(__name__)

PLATFORMS = [Platform.SENSOR]


def merged_config(entry: EastronSDMConfigEntry) -> dict:
    """data = initial configuration, options = later changes (take precedence)."""
    return {**entry.data, **entry.options}


def unique_id_for(entry: EastronSDMConfigEntry, key: str) -> str:
    return f"{entry.entry_id}_{key}"


async def async_setup_entry(hass: HomeAssistant, entry: EastronSDMConfigEntry) -> bool:
    conf = merged_config(entry)
    keys = [k for k in conf.get(CONF_REGISTERS, DEFAULT_REGISTER_KEYS) if k in REGISTERS_BY_KEY]
    registers = [REGISTERS_BY_KEY[k] for k in keys]

    _async_migrate_yaml_entities(hass, entry, conf.get(CONF_MIGRATE) or {})
    _async_remove_unselected_entities(hass, entry, set(keys))
    _async_cleanup_own_device(hass, entry, conf.get(CONF_DEVICE_ID))

    try:
        # Shared connection owned by HA's modbus integration; released on unload.
        unit = async_get_unit(hass, entry, modbus_params(conf), int(conf[CONF_SLAVE]))
    except HomeAssistantError as err:
        # Same gateway already in use with other link settings (e.g. TCP vs RTU).
        raise ConfigEntryError(str(err)) from err
    configure_unit(unit, conf)

    coordinator = EastronSDMCoordinator(
        hass,
        entry,
        unit,
        registers,
        conf.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL),
    )
    # Raises ConfigEntryNotReady if the meter is unreachable -> HA retries later.
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: EastronSDMConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_config_entry_device(
    hass: HomeAssistant, entry: EastronSDMConfigEntry, device: dr.DeviceEntry
) -> bool:
    """Allow deleting the integration's own (empty) device in the UI."""
    return True


def _async_migrate_yaml_entities(
    hass: HomeAssistant, entry: EastronSDMConfigEntry, mapping: dict[str, str]
) -> None:
    """Take over the entity IDs of old YAML modbus sensors.

    The old registry entry is removed and our sensor's entry gets exactly the
    same entity ID. Recorder, long-term statistics, the
    energy dashboard and InfluxDB are keyed by entity ID and therefore continue
    without a break. Whether the YAML sensors are really gone is checked
    beforehand in the config/options flow.
    """
    if not mapping:
        return
    ent_reg = er.async_get(hass)
    for key, old_entity_id in mapping.items():
        if key not in REGISTERS_BY_KEY:
            continue
        old = ent_reg.async_get(old_entity_id)
        if old is not None:
            if old.platform == DOMAIN:
                # Already ours (e.g. second run) -> nothing to do.
                continue
            ent_reg.async_remove(old_entity_id)
        elif hass.states.get(old_entity_id) is not None:
            # Active sensor without unique_id: leave it alone.
            _LOGGER.warning(
                "%s is still active and not in the entity registry - skipped",
                old_entity_id,
            )
            continue
        uid = unique_id_for(entry, key)
        current = ent_reg.async_get_entity_id("sensor", DOMAIN, uid)
        if current is None:
            current = ent_reg.async_get_or_create(
                "sensor",
                DOMAIN,
                uid,
                config_entry=entry,
                suggested_object_id=old_entity_id.split(".", 1)[1],
            ).entity_id
        if current != old_entity_id:
            # Rename our own entry instead of deleting and re-creating it:
            # HA restores a deleted entry with its previous entity ID, which
            # made the takeover fail in 0.1.0. The recorder logs that it cannot
            # migrate the short history of `current`, because the old ID is in
            # use; the sensor then simply continues writing to the old ID.
            try:
                ent_reg.async_update_entity(current, new_entity_id=old_entity_id)
            except ValueError as err:
                _LOGGER.error("Taking over %s failed: %s", old_entity_id, err)
                continue
        _LOGGER.info("Took over %s (%s)", old_entity_id, key)

    # One-time action: remove the mapping from the options.
    new_options = {**entry.options}
    new_options.pop(CONF_MIGRATE, None)
    new_data = {**entry.data}
    new_data.pop(CONF_MIGRATE, None)
    hass.config_entries.async_update_entry(entry, data=new_data, options=new_options)


def _async_remove_unselected_entities(
    hass: HomeAssistant, entry: EastronSDMConfigEntry, keys: set[str]
) -> None:
    """Remove entities of deselected registers from the entity registry."""
    ent_reg = er.async_get(hass)
    wanted = {unique_id_for(entry, k) for k in keys}
    for reg_entry in er.async_entries_for_config_entry(ent_reg, entry.entry_id):
        if reg_entry.unique_id not in wanted:
            ent_reg.async_remove(reg_entry.entity_id)


def _async_cleanup_own_device(
    hass: HomeAssistant, entry: EastronSDMConfigEntry, target_device_id: str | None
) -> None:
    """Remove our own device when the sensors are attached to a foreign device."""
    if not target_device_id:
        return
    dev_reg = dr.async_get(hass)
    if dev_reg.async_get(target_device_id) is None:
        return  # Target device missing -> sensors fall back to own device
    own = dev_reg.async_get_device_by_identifier((DOMAIN, entry.entry_id), entry.entry_id)
    if own is not None:
        dev_reg.async_remove_device(own.id)
