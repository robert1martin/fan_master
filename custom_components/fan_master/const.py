"""Constants for the Fan Master integration."""

DOMAIN = "fan_master"

MANUFACTURER = "M Engineering"
MODEL_MASTER = "RFHC Master"
MODEL_SLAVE = "RFHC Fan Controller"

CONF_MASTER_ID = "master_id"
CONF_SERIAL = "serial"

DEFAULT_PORT = 502
CONF_DIAG_PORT = "diag_port"
DEFAULT_DIAG_PORT = 10000

DEFAULT_SCAN_INTERVAL = 10
MIN_SCAN_INTERVAL = 5
MAX_SCAN_INTERVAL = 300

UNIQUE_ID_PREFIX = "rfhc_"
MAC_PREFIX = "0041000B"

MAX_SLAVES = 30
FAN_COUNT = 11

# Slave registers that can be written
REG_OPERATING_MODE = 20
REG_BOOST_LEVEL = 21
REG_DEBUG_MODE = 22

# Order matches the register value (0..4)
OPERATING_MODES = ["off", "auto", "heating", "cooling", "boost"]
OPERATING_MODE_BOOST = OPERATING_MODES.index("boost")
OPERATING_MODE_AUTO = OPERATING_MODES.index("auto")

# Order matches the register value (0..3)
ACTIVE_MODES = ["off", "boost", "heating", "cooling"]
