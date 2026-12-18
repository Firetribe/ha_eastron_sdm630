"""Config flow, device assignment and takeover of old YAML entities."""

from homeassistant import config_entries
from homeassistant.const import CONF_HOST, CONF_NAME, CONF_PORT, CONF_SCAN_INTERVAL
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

try:  # Home Assistant 2026.10+ serializes flow schemas with probatio
    from probatio import to_field_list as serialize_schema
except ImportError:  # older Home Assistant
    from voluptuous_serialize import convert as serialize_schema

from custom_components.eastron_sdm630.const import (
    CONF_CONNECT_DELAY,
    CONF_DEVICE_ID,
    CONF_NAME_PREFIX,
    CONF_PROTOCOL,
    CONF_REGISTERS,
    CONF_SLAVE,
    CONF_TIMEOUT,
    DOMAIN,
)

KEYS = ["l1_voltage", "l1_power", "total_power", "import_energy"]


def _conn(port: int) -> dict:
    return {
        CONF_NAME: "WP Zähler",
        CONF_HOST: "127.0.0.1",
        CONF_PORT: port,
        CONF_PROTOCOL: "tcp",
        CONF_SLAVE: 1,
        CONF_TIMEOUT: 2,
        CONF_CONNECT_DELAY: 0,
    }


def _make_heatpump(hass: HomeAssistant) -> dr.DeviceEntry:
    other = MockConfigEntry(domain="luxtronik2", title="Luxtronik")
    other.add_to_hass(hass)
    return dr.async_get(hass).async_get_or_create(
        config_entry_id=other.entry_id,
        identifiers={("luxtronik2", "330411-034_heatpump")},
        name="Vorratsraum WP",
        manufacturer="Novelan",
        model="LD5 REV",
    )


def _make_old_yaml_entities(hass: HomeAssistant) -> None:
    """As after removing the YAML: registry entries + restored state."""
    ent_reg = er.async_get(hass)
    ent_reg.async_get_or_create("sensor", "modbus", "sdm_total_power", suggested_object_id="wp_total_power")
    ent_reg.async_get_or_create("sensor", "modbus", "sdm_total_consumption", suggested_object_id="wp_total_consumption")
    hass.states.async_set("sensor.wp_total_power", "unavailable", {"restored": True})
    hass.states.async_set("sensor.wp_total_consumption", "unavailable", {"restored": True})


async def test_cannot_connect(hass: HomeAssistant) -> None:
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], _conn(1))
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "cannot_connect"}


async def test_slave_address_is_number_box(hass: HomeAssistant, fake_meter) -> None:
    """The meter address is a plain number input (no slider) and is stored as int."""
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    fields = serialize_schema(result["data_schema"], custom_serializer=cv.custom_serializer)
    slave = next(f for f in fields if f["name"] == CONF_SLAVE)
    assert slave["selector"]["number"]["mode"] == "box"

    # The frontend may send the number as float; unique ID and data must stay integer.
    result = await hass.config_entries.flow.async_configure(result["flow_id"], _conn(fake_meter.port) | {CONF_SLAVE: 1.0})
    assert result["step_id"] == "registers"
    flow = hass.config_entries.flow.async_get(result["flow_id"])
    assert flow["context"]["unique_id"] == f"127.0.0.1:{fake_meter.port}:1"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_REGISTERS: KEYS, CONF_SCAN_INTERVAL: 5}
    )
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    slave_value = result["data"][CONF_SLAVE]
    assert slave_value == 1 and isinstance(slave_value, int)
    await hass.async_block_till_done()


async def test_full_flow_with_device_and_migration(hass: HomeAssistant, fake_meter) -> None:
    # German HA instance: names and new entity IDs come from translations/de.json
    hass.config.language = "de"
    wp = _make_heatpump(hass)
    _make_old_yaml_entities(hass)

    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    assert result["step_id"] == "user"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], _conn(fake_meter.port))
    assert result["step_id"] == "registers"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_REGISTERS: KEYS, CONF_SCAN_INTERVAL: 5}
    )
    assert result["step_id"] == "device"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_DEVICE_ID: wp.id, CONF_NAME_PREFIX: "Stromzähler"}
    )
    assert result["step_id"] == "migrate"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {"total_power": "sensor.wp_total_power", "import_energy": "sensor.wp_total_consumption"},
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()

    entry = hass.config_entries.async_entries(DOMAIN)[0]
    ent_reg = er.async_get(hass)
    entities = {e.unique_id.split("_", 1)[1]: e for e in er.async_entries_for_config_entry(ent_reg, entry.entry_id)}
    assert set(entities) == set(KEYS)

    # Taken-over IDs
    assert entities["total_power"].entity_id == "sensor.wp_total_power"
    assert entities["import_energy"].entity_id == "sensor.wp_total_consumption"
    assert ent_reg.async_get("sensor.wp_total_power").platform == DOMAIN
    # New IDs with the device name as prefix
    assert entities["l1_voltage"].entity_id == "sensor.vorratsraum_wp_stromzahler_l1_spannung"

    # All attached to the heat pump, but the integration does not "own" the device
    assert {e.device_id for e in entities.values()} == {wp.id}
    assert dr.async_get(hass).async_get(wp.id).config_entry_id != entry.entry_id
    assert dr.async_get(hass).async_get_device_by_identifier((DOMAIN, entry.entry_id), entry.entry_id) is None

    assert hass.states.get("sensor.wp_total_power").state == "1600"
    assert hass.states.get("sensor.wp_total_consumption").state == "12345.67"
    assert hass.states.get("sensor.wp_total_consumption").attributes["state_class"] == "total_increasing"
    assert hass.states.get("sensor.vorratsraum_wp_stromzahler_l1_spannung").state == "230.1"
    assert hass.states.get("sensor.vorratsraum_wp_stromzahler_l1_spannung").attributes["friendly_name"] == "Vorratsraum WP Stromzähler L1 Spannung"
    # Migration runs once
    assert "migrate" not in entry.options

    # Only one request per cycle
    assert set(fake_meter.requests[-1:]) == {(0x0000, 0x004A)}

    # Options: detach device -> own device, IDs unchanged
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"next_step_id": "device"})
    result = await hass.config_entries.options.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    own = dr.async_get(hass).async_get_device_by_identifier((DOMAIN, entry.entry_id), entry.entry_id)
    assert own is not None and own.name == "WP Zähler"
    assert ent_reg.async_get("sensor.wp_total_power").device_id == own.id
    assert hass.states.get("sensor.wp_total_power").state == "1600"

    # Options: deselect register -> entity removed
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"next_step_id": "registers"})
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_REGISTERS: ["total_power", "import_energy"], CONF_SCAN_INTERVAL: 10}
    )
    await hass.async_block_till_done()
    assert ent_reg.async_get("sensor.vorratsraum_wp_stromzahler_l1_spannung") is None
    assert len(er.async_entries_for_config_entry(ent_reg, entry.entry_id)) == 2

    # Back to the heat pump: own device is cleaned up
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"next_step_id": "device"})
    result = await hass.config_entries.options.async_configure(result["flow_id"], {CONF_DEVICE_ID: wp.id})
    await hass.async_block_till_done()
    assert dr.async_get(hass).async_get_device_by_identifier((DOMAIN, entry.entry_id), entry.entry_id) is None
    assert ent_reg.async_get("sensor.wp_total_power").device_id == wp.id


async def test_migration_refused_while_yaml_active(hass: HomeAssistant, fake_meter) -> None:
    ent_reg = er.async_get(hass)
    ent_reg.async_get_or_create("sensor", "modbus", "sdm_total_power", suggested_object_id="wp_total_power")
    hass.states.async_set("sensor.wp_total_power", "1500")  # YAML still provides it

    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], _conn(fake_meter.port))
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_REGISTERS: KEYS, CONF_SCAN_INTERVAL: 5})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["step_id"] == "migrate"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"total_power": "sensor.wp_total_power"})
    assert result["errors"] == {"base": "yaml_still_active"}
    # Continue without takeover, own device
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert hass.states.get("sensor.wp_zahler_total_power").state == "1600"


async def test_counter_glitch_filtered(hass: HomeAssistant, fake_meter) -> None:
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="SDM",
        data={k: v for k, v in _conn(fake_meter.port).items() if k != CONF_NAME},
        options={CONF_REGISTERS: ["import_energy"], CONF_SCAN_INTERVAL: 5},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    eid = "sensor.sdm_total_import"
    assert hass.states.get(eid).state == "12345.67"
    coordinator = entry.runtime_data
    fake_meter.set(0x0048, 0.0)  # typical SDM read glitch
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert hass.states.get(eid).state == "12345.67"
    fake_meter.set(0x0048, 12346.5)
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert hass.states.get(eid).state == "12346.5"


async def test_english_names_and_default_prefix(hass: HomeAssistant, fake_meter) -> None:
    wp = _make_heatpump(hass)
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Eastron SDM",
        data={k: v for k, v in _conn(fake_meter.port).items() if k != CONF_NAME},
        # No name_prefix stored -> language default ("Energy meter")
        options={CONF_REGISTERS: ["l1_voltage"], CONF_SCAN_INTERVAL: 5, CONF_DEVICE_ID: wp.id},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    state = hass.states.get("sensor.vorratsraum_wp_energy_meter_l1_voltage")
    assert state is not None
    assert state.attributes["friendly_name"] == "Vorratsraum WP Energy meter L1 voltage"


async def test_takeover_via_options_for_existing_entity(hass: HomeAssistant, fake_meter) -> None:
    """Regression test for 0.1.0: taking over an ID for an entity that already exists."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="SDM",
        data={k: v for k, v in _conn(fake_meter.port).items() if k != CONF_NAME},
        options={CONF_REGISTERS: ["import_energy"], CONF_SCAN_INTERVAL: 5},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    ent_reg = er.async_get(hass)
    assert ent_reg.async_get("sensor.sdm_total_import") is not None

    _make_old_yaml_entities(hass)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"next_step_id": "migrate"})
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"import_energy": "sensor.wp_total_consumption"}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()

    reg_entry = ent_reg.async_get("sensor.wp_total_consumption")
    assert reg_entry is not None and reg_entry.platform == DOMAIN
    assert ent_reg.async_get("sensor.sdm_total_import") is None
    assert hass.states.get("sensor.wp_total_consumption").state == "12345.67"
    assert "migrate" not in entry.options

    # Survives a reload (the deleted-entry restore was the 0.1.0 bug)
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert ent_reg.async_get("sensor.wp_total_consumption").platform == DOMAIN
