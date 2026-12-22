"""Constants for Rinnai Water Heater Monitoring."""

from __future__ import annotations

import logging
from typing import Final

LOGGER: Final = logging.getLogger(__package__)

DOMAIN: Final = "rinnai"

ATTRIBUTION: Final = "Data provided by Rinnai"

# Configuration keys
CONF_MAINT_INTERVAL_ENABLED: Final = "maint_interval_enabled"
DEFAULT_MAINT_INTERVAL_ENABLED: Final = True

# Legacy option (minutes). Still read so existing entries keep their setting
# until the user saves the options form again.
CONF_MAINT_INTERVAL_MINUTES: Final = "maint_interval_minutes"
DEFAULT_MAINT_INTERVAL_MINUTES: Final = 5

# Maintenance retrieval interval in seconds (local and hybrid modes only).
# The diagnostic ``m##_`` fields (outlet/inlet temperature, flow rate, heat
# exchanger temperature, bypass position, ...) only refresh after a
# maintenance retrieval, so this sets their effective resolution.
CONF_MAINT_INTERVAL_SECONDS: Final = "maint_interval_seconds"
DEFAULT_MAINT_INTERVAL_SECONDS: Final = DEFAULT_MAINT_INTERVAL_MINUTES * 60
MIN_MAINT_INTERVAL_SECONDS: Final = 10
MAX_MAINT_INTERVAL_SECONDS: Final = 3600

# Default status poll interval. In local/hybrid mode the poll is shortened to
# match a faster maintenance interval so the refreshed fields are read promptly.
DEFAULT_POLL_INTERVAL_SECONDS: Final = 60

CONF_RECIRCULATION_DURATION: Final = "recirculation_duration"
DEFAULT_RECIRCULATION_DURATION: Final = 10

# Temperature range configuration
CONF_MIN_TEMP: Final = "min_temp"
CONF_MAX_TEMP: Final = "max_temp"
DEFAULT_MIN_TEMP: Final = 110  # Conservative default for safety
DEFAULT_MAX_TEMP: Final = 140
ABSOLUTE_MIN_TEMP: Final = 98  # Hardware absolute minimum
ABSOLUTE_MAX_TEMP: Final = 140  # Hardware absolute maximum

# Token storage keys
CONF_REFRESH_TOKEN: Final = "conf_refresh_token"
CONF_ACCESS_TOKEN: Final = "conf_access_token"

# Password storage (optional - for automatic re-authentication)
CONF_SAVE_PASSWORD: Final = "save_password"
CONF_STORED_PASSWORD: Final = "stored_password"
DEFAULT_SAVE_PASSWORD: Final = False

# Connection modes
CONF_CONNECTION_MODE: Final = "connection_mode"
CONNECTION_MODE_CLOUD: Final = "cloud"
CONNECTION_MODE_LOCAL: Final = "local"
CONNECTION_MODE_HYBRID: Final = "hybrid"

# Local connection settings
CONF_HOST: Final = "host"
LOCAL_PORT: Final = 9798

# Unit string used for the flow sensor before 2.4.0; long-term statistics
# recorded with it are relabelled to gal/min on setup.
LEGACY_FLOW_UNIT: Final = "gpm"

# Maintenance code 07 (water flow control position) raw value -> sensor state.
# Rinnai's technical data sheets define it as 0 = mid, 1 = open, 2 = closed.
WATER_FLOW_CONTROL_STATES: Final[dict[int, str]] = {0: "mid", 1: "open", 2: "closed"}
