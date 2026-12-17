"""Constants for the Eastron SDM integration."""

from __future__ import annotations

from homeassistant.core import HomeAssistant

DOMAIN = "eastron_sdm630"

CONF_PROTOCOL = "protocol"
CONF_SLAVE = "slave"
CONF_TIMEOUT = "timeout"
CONF_CONNECT_DELAY = "connect_delay"
CONF_REGISTERS = "registers"
CONF_DEVICE_ID = "device_id"
CONF_NAME_PREFIX = "name_prefix"
CONF_MIGRATE = "migrate"

PROTOCOL_TCP = "tcp"
PROTOCOL_RTU_OVER_TCP = "rtuovertcp"

DEFAULT_PORT = 502
DEFAULT_SLAVE = 1
DEFAULT_SCAN_INTERVAL = 5
DEFAULT_TIMEOUT = 5
DEFAULT_CONNECT_DELAY = 0
# Default prefix for sensor names on a foreign device, by HA language.
DEFAULT_NAME_PREFIXES = {"de": "Stromzähler", "en": "Energy meter"}

# The SDM630 returns at most 40 values (80 registers) per request.
MAX_REGISTERS_PER_READ = 80
# Gaps up to this size are read along instead of starting a new request.
MAX_GAP_REGISTERS = 40
# Pause between two requests (RS485 gateways dislike back-to-back requests).
INTER_REQUEST_DELAY = 0.05


def default_name_prefix(hass: HomeAssistant) -> str:
    """Name prefix suggested for sensors on a foreign device."""
    language = (hass.config.language or "en").split("-")[0]
    return DEFAULT_NAME_PREFIXES.get(language, DEFAULT_NAME_PREFIXES["en"])
