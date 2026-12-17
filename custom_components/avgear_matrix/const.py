"""Constants for the AVGear Matrix integration."""

from datetime import timedelta

DOMAIN = "avgear_matrix"
MANUFACTURER = "AVGear"
DEVICE_NAME = "AVGear Matrix"

SCAN_INTERVAL = timedelta(seconds=30)

DEFAULT_PORT = 4001

# Seconds to wait after switching the matrix on before querying it, so it
# has finished booting and answers.
POWER_ON_DELAY = 2

UNKNOWN = "Unknown"
