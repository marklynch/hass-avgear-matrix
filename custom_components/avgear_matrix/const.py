"""Constants for the AVGear Matrix integration."""

from datetime import timedelta

DOMAIN = "avgear_matrix"
MANUFACTURER = "AVGear"
DEVICE_NAME = "AVGear Matrix"

SCAN_INTERVAL = timedelta(seconds=30)

DEFAULT_PORT = 4001

# Config entry data key: the short device ID, stored when an entry is
# reconfigured so it survives a change of host or port.
CONF_SHORT_ID = "short_id"

# Seconds to wait after switching the matrix on before querying it, so it
# has finished booting and answers.
POWER_ON_DELAY = 2

UNKNOWN = "Unknown"
