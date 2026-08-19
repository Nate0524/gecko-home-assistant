"""Constants for Gecko."""

import json
import pathlib

from geckolib import VERSION as GECKOLIB_VERSION
from geckolib.driver.protocol.watercare import GeckoScheduleType, GeckoWaterCareId

# Base component constants, some loaded directly from the manifest
_LOADER_PATH = pathlib.Path(__loader__.path)
_MANIFEST_PATH = _LOADER_PATH.parent / "manifest.json"
with pathlib.Path.open(_MANIFEST_PATH, encoding="Latin1") as json_file:
    data = json.load(json_file)
NAME = f"{data['name']}"
DOMAIN = f"{data['domain']}"
DOMAIN_DATA = f"{DOMAIN}_data"
VERSION = f"{data['version']}"
ISSUE_URL = f"{data['issue_tracker']}"

# Icons
ICON = "mdi:format-quote-close"

# Device classes
BINARY_SENSOR_DEVICE_CLASS = "connectivity"

# Platforms
BINARY_SENSOR = "binary_sensor"
BUTTON = "button"
FAN = "fan"
SENSOR = "sensor"
SWITCH = "switch"
CLIMATE = "climate"
LIGHT = "light"
SELECT = "select"
WATER_HEATER = "water_heater"
DATE = "date"
NUMBER = "number"
PLATFORMS = [
    BINARY_SENSOR,
    BUTTON,
    FAN,
    SENSOR,
    SWITCH,
    CLIMATE,
    LIGHT,
    SELECT,
    WATER_HEATER,
    DATE,
    NUMBER,
]

# Option keys
SHOW_PING_KEY = "show_ping"

# Configuration and options
CONF_SPA_NAME = "spaname"
CONF_SPA_IDENTIFIER = "spaidentifier"
CONF_SPA_ADDRESS = "spaipaddress"
CONF_CLIENT_ID = "clientid"

# Defaults
DEFAULT_NAME = DOMAIN

# Watercare mode / schedule-type name<->id maps, shared by the watercare
# schedule services (__init__.py) and the watercare schedules sensor
# (sensor.py) so the two stay in sync from a single source of truth.
MODE_NAME_TO_ID = {
    "away_from_home": GeckoWaterCareId.AWAY_FROM_HOME,
    "standard": GeckoWaterCareId.STANDARD,
    "energy_saving": GeckoWaterCareId.ENERGY_SAVING,
    "super_energy_saving": GeckoWaterCareId.SUPER_ENERGY_SAVING,
    "weekender": GeckoWaterCareId.WEEKENDER,
}
SCHEDULE_TYPE_NAME_TO_ID = {
    "economy": GeckoScheduleType.ECONOMY,
    "filtration": GeckoScheduleType.FILTRATION,
}

# Dispatcher signal fired after an add/modify/delete/refresh watercare
# schedule service call completes successfully, so the watercare schedules
# sensor can refresh immediately instead of waiting for its next scheduled
# poll. Declared once here (rather than duplicated as a literal in both
# __init__.py and sensor.py) so the two can never drift out of sync.
SIGNAL_WATERCARE_SCHEDULES_UPDATED = f"{DOMAIN}_watercare_schedules_updated"


STARTUP_MESSAGE = f"""
-------------------------------------------------------------------
{NAME}
Version: {VERSION}
Gecko Lib: {GECKOLIB_VERSION}
This is a custom integration!
If you have any issues with this you need to open an issue here:
{ISSUE_URL}
-------------------------------------------------------------------
"""
