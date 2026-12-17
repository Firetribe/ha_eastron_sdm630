"""Konstanten für die Eastron-SDM630-Integration."""

from __future__ import annotations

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
DEFAULT_NAME_PREFIX = "Stromzähler"

# Das SDM630 liefert höchstens 40 Werte (80 Register) pro Anfrage.
MAX_REGISTERS_PER_READ = 80
# Lücken bis zu dieser Größe werden mitgelesen statt eine neue Anfrage zu starten.
MAX_GAP_REGISTERS = 40
# Pause zwischen zwei Anfragen (RS485-Gateways mögen keine Dauerfeuer).
INTER_REQUEST_DELAY = 0.05
