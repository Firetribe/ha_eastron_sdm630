"""Config and options flow."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.components.modbus import async_get_temporary_unit
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.const import CONF_HOST, CONF_NAME, CONF_PORT, CONF_SCAN_INTERVAL
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import selector
from modbus_connection import ModbusError

from .connection import configure_unit, modbus_params
from .const import (
    CONF_CONNECT_DELAY,
    CONF_DEVICE_ID,
    CONF_MIGRATE,
    CONF_NAME_PREFIX,
    CONF_PROTOCOL,
    CONF_REGISTERS,
    CONF_SLAVE,
    CONF_TIMEOUT,
    DEFAULT_CONNECT_DELAY,
    DEFAULT_PORT,
    DEFAULT_SCAN_INTERVAL,
    DEFAULT_SLAVE,
    DEFAULT_TIMEOUT,
    DOMAIN,
    PROTOCOL_RTU_OVER_TCP,
    PROTOCOL_TCP,
    default_name_prefix,
)
from .registers import DEFAULT_REGISTER_KEYS, REGISTERS, REGISTERS_BY_KEY

MODBUS_DOMAIN = "modbus"


# --------------------------------------------------------------------------
# Schemas
# --------------------------------------------------------------------------


def _connection_schema(defaults: dict[str, Any], with_name: bool) -> vol.Schema:
    fields: dict[Any, Any] = {}
    if with_name:
        fields[vol.Required(CONF_NAME, default=defaults.get(CONF_NAME, "Eastron SDM"))] = str
    fields.update(
        {
            vol.Required(CONF_HOST, default=defaults.get(CONF_HOST, "")): str,
            vol.Required(CONF_PORT, default=defaults.get(CONF_PORT, DEFAULT_PORT)): vol.All(
                vol.Coerce(int), vol.Range(min=1, max=65535)
            ),
            vol.Required(
                CONF_PROTOCOL, default=defaults.get(CONF_PROTOCOL, PROTOCOL_TCP)
            ): selector.SelectSelector(
                selector.SelectSelectorConfig(
                    options=[PROTOCOL_TCP, PROTOCOL_RTU_OVER_TCP],
                    translation_key=CONF_PROTOCOL,
                    mode=selector.SelectSelectorMode.DROPDOWN,
                )
            ),
            # Plain number box: with min/max alone the frontend would render a slider.
            vol.Required(CONF_SLAVE, default=defaults.get(CONF_SLAVE, DEFAULT_SLAVE)): vol.All(
                selector.NumberSelector(
                    selector.NumberSelectorConfig(
                        min=1, max=247, step=1, mode=selector.NumberSelectorMode.BOX
                    )
                ),
                vol.Coerce(int),
            ),
            vol.Required(
                CONF_TIMEOUT, default=defaults.get(CONF_TIMEOUT, DEFAULT_TIMEOUT)
            ): vol.All(vol.Coerce(float), vol.Range(min=1, max=60)),
            vol.Required(
                CONF_CONNECT_DELAY,
                default=defaults.get(CONF_CONNECT_DELAY, DEFAULT_CONNECT_DELAY),
            ): vol.All(vol.Coerce(float), vol.Range(min=0, max=30)),
        }
    )
    return vol.Schema(fields)


def _registers_schema(defaults: dict[str, Any]) -> vol.Schema:
    return vol.Schema(
        {
            vol.Required(
                CONF_REGISTERS,
                default=defaults.get(CONF_REGISTERS, DEFAULT_REGISTER_KEYS),
            ): selector.SelectSelector(
                selector.SelectSelectorConfig(
                    # Labels come from translations: selector.registers.options.<key>
                    options=[r.key for r in REGISTERS],
                    translation_key=CONF_REGISTERS,
                    multiple=True,
                    mode=selector.SelectSelectorMode.LIST,
                )
            ),
            vol.Required(
                CONF_SCAN_INTERVAL,
                default=defaults.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL),
            ): selector.NumberSelector(
                selector.NumberSelectorConfig(
                    min=1, max=3600, step=1, unit_of_measurement="s",
                    mode=selector.NumberSelectorMode.BOX,
                )
            ),
        }
    )


def _device_schema(defaults: dict[str, Any], default_prefix: str) -> vol.Schema:
    return vol.Schema(
        {
            vol.Optional(
                CONF_DEVICE_ID,
                description={"suggested_value": defaults.get(CONF_DEVICE_ID)},
            ): selector.DeviceSelector(),
            vol.Optional(
                CONF_NAME_PREFIX,
                description={
                    "suggested_value": defaults.get(CONF_NAME_PREFIX, default_prefix)
                },
            ): str,
        }
    )


def _migrate_schema(keys: list[str]) -> vol.Schema:
    """One selector per chosen register: which old YAML entity to take over?

    Field labels come from translations (step.migrate.data.<key>).
    """
    entity_sel = selector.EntitySelector(
        selector.EntitySelectorConfig(integration=MODBUS_DOMAIN, domain="sensor")
    )
    return vol.Schema(
        {vol.Optional(k): entity_sel for k in keys if k in REGISTERS_BY_KEY}
    )


# --------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------


async def _test_connection(hass: HomeAssistant, conf: dict[str, Any]) -> str | None:
    """Read register 0x0000 once through HA's Modbus connections."""
    try:
        async with async_get_temporary_unit(
            hass, modbus_params(conf), int(conf[CONF_SLAVE])
        ) as unit:
            configure_unit(unit, conf)
            await unit.read_input_registers(0x0000, 2)
    except (ModbusError, OSError):
        return "cannot_connect"
    except HomeAssistantError:
        # The gateway is already used with different link settings.
        return "device_in_use"
    return None


def _has_modbus_sensors(hass: HomeAssistant) -> bool:
    ent_reg = er.async_get(hass)
    return any(
        e.platform == MODBUS_DOMAIN and e.domain == "sensor"
        for e in ent_reg.entities.values()
    )


def _parse_migration(
    hass: HomeAssistant, keys: list[str], user_input: dict[str, Any]
) -> tuple[dict[str, str], dict[str, str], dict[str, str]]:
    """Return (mapping key->entity_id, errors, placeholders)."""
    mapping: dict[str, str] = {}
    for key in keys:
        if entity_id := user_input.get(key):
            mapping[key] = entity_id
    if not mapping:
        return mapping, {}, {}
    if len(set(mapping.values())) != len(mapping):
        return mapping, {"base": "duplicate_entity"}, {}
    still_active = [
        entity_id
        for entity_id in mapping.values()
        if (state := hass.states.get(entity_id)) is not None
        and not state.attributes.get("restored")
    ]
    if still_active:
        return mapping, {"base": "yaml_still_active"}, {"entities": ", ".join(still_active)}
    return mapping, {}, {}


# --------------------------------------------------------------------------
# Config Flow
# --------------------------------------------------------------------------


class EastronSDMConfigFlow(ConfigFlow, domain=DOMAIN):
    """Set up via the UI."""

    VERSION = 1

    def __init__(self) -> None:
        self._data: dict[str, Any] = {}
        self._options: dict[str, Any] = {}

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> EastronSDMOptionsFlow:
        return EastronSDMOptionsFlow()

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            await self.async_set_unique_id(
                f"{user_input[CONF_HOST]}:{user_input[CONF_PORT]}:{user_input[CONF_SLAVE]}"
            )
            self._abort_if_unique_id_configured()
            if (error := await _test_connection(self.hass, user_input)) is None:
                self._data = user_input
                return await self.async_step_registers()
            errors["base"] = error
        return self.async_show_form(
            step_id="user",
            data_schema=_connection_schema(user_input or {}, with_name=True),
            errors=errors,
        )

    async def async_step_registers(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            if not user_input[CONF_REGISTERS]:
                errors["base"] = "no_registers"
            else:
                user_input[CONF_SCAN_INTERVAL] = int(user_input[CONF_SCAN_INTERVAL])
                self._options.update(user_input)
                return await self.async_step_device()
        return self.async_show_form(
            step_id="registers", data_schema=_registers_schema({}), errors=errors
        )

    async def async_step_device(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is not None:
            self._options[CONF_DEVICE_ID] = user_input.get(CONF_DEVICE_ID)
            self._options[CONF_NAME_PREFIX] = user_input.get(CONF_NAME_PREFIX, "")
            if _has_modbus_sensors(self.hass):
                return await self.async_step_migrate()
            return self._create()
        return self.async_show_form(
            step_id="device",
            data_schema=_device_schema({}, default_name_prefix(self.hass)),
        )

    async def async_step_migrate(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        keys = self._options[CONF_REGISTERS]
        errors: dict[str, str] = {}
        placeholders: dict[str, str] = {"entities": ""}
        if user_input is not None:
            mapping, errors, extra = _parse_migration(self.hass, keys, user_input)
            placeholders.update(extra)
            if not errors:
                if mapping:
                    self._options[CONF_MIGRATE] = mapping
                return self._create()
        return self.async_show_form(
            step_id="migrate",
            data_schema=self.add_suggested_values_to_schema(
                _migrate_schema(keys), user_input or {}
            ),
            errors=errors,
            description_placeholders=placeholders,
        )

    def _create(self) -> ConfigFlowResult:
        data = {**self._data}
        title = data.pop(CONF_NAME)
        return self.async_create_entry(title=title, data=data, options=self._options)


# --------------------------------------------------------------------------
# Options Flow
# --------------------------------------------------------------------------


class EastronSDMOptionsFlow(OptionsFlowWithReload):
    """Later changes; every change reloads the integration."""

    @property
    def _current(self) -> dict[str, Any]:
        return {**self.config_entry.data, **self.config_entry.options}

    def _save(self, changes: dict[str, Any]) -> ConfigFlowResult:
        return self.async_create_entry(data={**self.config_entry.options, **changes})

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        return self.async_show_menu(
            step_id="init",
            menu_options=["registers", "device", "connection", "migrate"],
        )

    async def async_step_connection(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            if (error := await _test_connection(self.hass, user_input)) is None:
                return self._save(user_input)
            errors["base"] = error
        return self.async_show_form(
            step_id="connection",
            data_schema=_connection_schema(user_input or self._current, with_name=False),
            errors=errors,
        )

    async def async_step_registers(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            if not user_input[CONF_REGISTERS]:
                errors["base"] = "no_registers"
            else:
                user_input[CONF_SCAN_INTERVAL] = int(user_input[CONF_SCAN_INTERVAL])
                return self._save(user_input)
        return self.async_show_form(
            step_id="registers",
            data_schema=_registers_schema(self._current),
            errors=errors,
        )

    async def async_step_device(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is not None:
            return self._save(
                {
                    CONF_DEVICE_ID: user_input.get(CONF_DEVICE_ID),
                    CONF_NAME_PREFIX: user_input.get(CONF_NAME_PREFIX, ""),
                }
            )
        return self.async_show_form(
            step_id="device",
            data_schema=_device_schema(self._current, default_name_prefix(self.hass)),
        )

    async def async_step_migrate(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        keys = self._current.get(CONF_REGISTERS, DEFAULT_REGISTER_KEYS)
        errors: dict[str, str] = {}
        placeholders: dict[str, str] = {"entities": ""}
        if user_input is not None:
            mapping, errors, extra = _parse_migration(self.hass, keys, user_input)
            placeholders.update(extra)
            if not errors:
                if not mapping:
                    return self.async_abort(reason="nothing_to_migrate")
                return self._save({CONF_MIGRATE: mapping})
        return self.async_show_form(
            step_id="migrate",
            data_schema=self.add_suggested_values_to_schema(
                _migrate_schema(keys), user_input or {}
            ),
            errors=errors,
            description_placeholders=placeholders,
        )
