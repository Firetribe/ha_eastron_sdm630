"""Eastron SDM630 über Modbus TCP / RTU-over-TCP, komplett per UI konfiguriert."""

from __future__ import annotations

import logging

from homeassistant.const import (
    CONF_HOST,
    CONF_PORT,
    CONF_SCAN_INTERVAL,
    Platform,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr, entity_registry as er

from .const import (
    CONF_CONNECT_DELAY,
    CONF_DEVICE_ID,
    CONF_MIGRATE,
    CONF_PROTOCOL,
    CONF_REGISTERS,
    CONF_SLAVE,
    CONF_TIMEOUT,
    DEFAULT_CONNECT_DELAY,
    DEFAULT_SCAN_INTERVAL,
    DEFAULT_TIMEOUT,
    DOMAIN,
    PROTOCOL_TCP,
)
from .coordinator import SDM630ConfigEntry, SDM630Coordinator
from .modbus import ModbusClient
from .registers import DEFAULT_REGISTER_KEYS, REGISTERS_BY_KEY

_LOGGER = logging.getLogger(__name__)

PLATFORMS = [Platform.SENSOR]


def merged_config(entry: SDM630ConfigEntry) -> dict:
    """data = Erstkonfiguration, options = spätere Änderungen (haben Vorrang)."""
    return {**entry.data, **entry.options}


def unique_id_for(entry: SDM630ConfigEntry, key: str) -> str:
    return f"{entry.entry_id}_{key}"


async def async_setup_entry(hass: HomeAssistant, entry: SDM630ConfigEntry) -> bool:
    conf = merged_config(entry)
    keys = [k for k in conf.get(CONF_REGISTERS, DEFAULT_REGISTER_KEYS) if k in REGISTERS_BY_KEY]
    registers = [REGISTERS_BY_KEY[k] for k in keys]

    _async_migrate_yaml_entities(hass, entry, conf.get(CONF_MIGRATE) or {})
    _async_remove_unselected_entities(hass, entry, set(keys))
    _async_cleanup_own_device(hass, entry, conf.get(CONF_DEVICE_ID))

    client = ModbusClient(
        conf[CONF_HOST],
        conf[CONF_PORT],
        conf.get(CONF_PROTOCOL, PROTOCOL_TCP),
        conf.get(CONF_TIMEOUT, DEFAULT_TIMEOUT),
        conf.get(CONF_CONNECT_DELAY, DEFAULT_CONNECT_DELAY),
    )
    coordinator = SDM630Coordinator(
        hass,
        entry,
        client,
        conf[CONF_SLAVE],
        registers,
        conf.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL),
    )
    entry.async_on_unload(client.close)
    # Wirft ConfigEntryNotReady, wenn der Zähler nicht erreichbar ist -> HA versucht es später erneut.
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: SDM630ConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_config_entry_device(
    hass: HomeAssistant, entry: SDM630ConfigEntry, device: dr.DeviceEntry
) -> bool:
    """Erlaubt das Löschen des eigenen (leeren) Geräts in der UI."""
    return True


def _async_migrate_yaml_entities(
    hass: HomeAssistant, entry: SDM630ConfigEntry, mapping: dict[str, str]
) -> None:
    """Übernimmt die Entity-IDs alter YAML-Modbus-Sensoren.

    Das alte Registry-Objekt wird gelöscht und für unseren Sensor ein neues mit
    genau derselben Entity-ID angelegt. Recorder, Langzeitstatistik,
    Energie-Dashboard und InfluxDB arbeiten mit der Entity-ID und laufen
    dadurch ohne Bruch weiter. Die Prüfung, ob die YAML-Sensoren wirklich
    abgeschaltet sind, passiert vorher im Konfigurationsdialog.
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
                # Gehört schon uns (z. B. zweiter Durchlauf) -> nichts zu tun.
                continue
            ent_reg.async_remove(old_entity_id)
        elif hass.states.get(old_entity_id) is not None:
            # Sensor ohne unique_id, der noch aktiv ist: nicht anfassen.
            _LOGGER.warning(
                "%s ist noch aktiv und nicht in der Registry - übersprungen",
                old_entity_id,
            )
            continue
        uid = unique_id_for(entry, key)
        if current := ent_reg.async_get_entity_id("sensor", DOMAIN, uid):
            ent_reg.async_remove(current)
        new = ent_reg.async_get_or_create(
            "sensor",
            DOMAIN,
            uid,
            config_entry=entry,
            suggested_object_id=old_entity_id.split(".", 1)[1],
        )
        if new.entity_id != old_entity_id:
            _LOGGER.error(
                "Übernahme von %s fehlgeschlagen, neue Entity-ID ist %s",
                old_entity_id,
                new.entity_id,
            )
        else:
            _LOGGER.info("%s übernommen (%s)", old_entity_id, key)

    # Einmalige Aktion: Zuordnung aus den Optionen entfernen.
    new_options = {**entry.options}
    new_options.pop(CONF_MIGRATE, None)
    new_data = {**entry.data}
    new_data.pop(CONF_MIGRATE, None)
    hass.config_entries.async_update_entry(entry, data=new_data, options=new_options)


def _async_remove_unselected_entities(
    hass: HomeAssistant, entry: SDM630ConfigEntry, keys: set[str]
) -> None:
    """Entitäten abgewählter Register aus der Registry entfernen."""
    ent_reg = er.async_get(hass)
    wanted = {unique_id_for(entry, k) for k in keys}
    for reg_entry in er.async_entries_for_config_entry(ent_reg, entry.entry_id):
        if reg_entry.unique_id not in wanted:
            ent_reg.async_remove(reg_entry.entity_id)


def _async_cleanup_own_device(
    hass: HomeAssistant, entry: SDM630ConfigEntry, target_device_id: str | None
) -> None:
    """Eigenes Gerät entfernen, wenn die Sensoren an einem fremden Gerät hängen."""
    if not target_device_id:
        return
    dev_reg = dr.async_get(hass)
    if dev_reg.async_get(target_device_id) is None:
        return  # Zielgerät fehlt -> Sensor fällt auf eigenes Gerät zurück
    own = dev_reg.async_get_device(identifiers={(DOMAIN, entry.entry_id)})
    if own is not None:
        dev_reg.async_update_device(own.id, remove_config_entry_id=entry.entry_id)
