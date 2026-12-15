"""Water Heater entity for Rinnai Control-R integration."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    # Home Assistant 2026.9+ resolves "voluptuous" to probatio at runtime, so
    # type-check against probatio; importing voluptuous keeps older versions working.
    import probatio as vol
else:
    import voluptuous as vol
from homeassistant.components.water_heater import (
    ATTR_TEMPERATURE,
    STATE_GAS,
    STATE_OFF,
    STATE_ON,
    WaterHeaterEntity,
    WaterHeaterEntityFeature,
)
from homeassistant.const import UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_platform
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util.unit_conversion import TemperatureConverter

from . import RinnaiConfigEntry
from .const import (
    ABSOLUTE_MAX_TEMP,
    ABSOLUTE_MIN_TEMP,
    CONF_MAX_TEMP,
    CONF_MIN_TEMP,
    DEFAULT_MAX_TEMP,
    DEFAULT_MIN_TEMP,
    LOGGER,
)
from .device import RinnaiDeviceDataUpdateCoordinator
from .entity import RinnaiEntity

STATE_IDLE = "idle"

# Limit concurrent updates per platform
PARALLEL_UPDATES = 1

OPERATION_LIST = [STATE_OFF, STATE_ON]
ATTR_RECIRCULATION_MINUTES = "recirculation_minutes"
SERVICE_START_RECIRCULATION = "start_recirculation"
SERVICE_STOP_RECIRCULATION = "stop_recirculation"

# The Rinnai app hardcodes recirculation durations to certain intervals
RECIRCULATION_MINUTE_OPTIONS = {
    5,
    15,
    30,
    45,
    60,
    75,
    90,
    105,
    120,
    135,
    150,
    165,
    180,
    195,
    210,
    225,
    240,
    255,
    270,
    285,
    300,
}

# Temperature limits in Fahrenheit
# Note: These are hardware limits - actual limits are configurable per user
HARDWARE_MIN_TEMP_F = ABSOLUTE_MIN_TEMP
HARDWARE_MAX_TEMP_F = ABSOLUTE_MAX_TEMP
TEMP_STEP = 1  # Allows UI to select any value, validation restricts to valid setpoints

# Valid temperature setpoints in Fahrenheit
# Note: Non-uniform increments (2°F from 98-110, then 5°F from 110-140)
VALID_TEMPERATURES = {98, 100, 102, 104, 106, 108, 110, 115, 120, 125, 130, 135, 140}

VALID_TEMP_LIST = sorted(VALID_TEMPERATURES)


async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: RinnaiConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the Rinnai Water heater from config entry."""
    # Store callback for dynamic device support
    from homeassistant.const import Platform

    config_entry.runtime_data.entity_adders[Platform.WATER_HEATER] = async_add_entities

    # Get configured temperature range from options
    min_temp = config_entry.options.get(CONF_MIN_TEMP, DEFAULT_MIN_TEMP)
    max_temp = config_entry.options.get(CONF_MAX_TEMP, DEFAULT_MAX_TEMP)

    # Filter valid temperatures based on configured range
    valid_temps_for_range = sorted(
        [t for t in VALID_TEMPERATURES if min_temp <= t <= max_temp]
    )

    LOGGER.debug(
        "Setting up water heater with temp range %d-%d°F (%d valid setpoints)",
        min_temp,
        max_temp,
        len(valid_temps_for_range),
    )

    LOGGER.debug("Setting up Rinnai water heater entities")
    entities = [
        RinnaiWaterHeater(device, valid_temps_for_range)
        for device in config_entry.runtime_data.devices
    ]
    async_add_entities(entities)
    LOGGER.debug("Added %d water heater entities", len(entities))

    platform = entity_platform.async_get_current_platform()

    platform.async_register_entity_service(
        SERVICE_START_RECIRCULATION,
        {
            vol.Required(ATTR_RECIRCULATION_MINUTES, default=5): vol.All(
                vol.Coerce(int), vol.In(RECIRCULATION_MINUTE_OPTIONS)
            )
        },
        "async_start_recirculation",
    )

    platform.async_register_entity_service(
        SERVICE_STOP_RECIRCULATION, {}, "async_stop_recirculation"
    )


class RinnaiWaterHeater(RinnaiEntity, WaterHeaterEntity):
    """Water Heater entity for a Rinnai Device."""

    _attr_operation_list = OPERATION_LIST
    _attr_supported_features = (
        WaterHeaterEntityFeature.AWAY_MODE
        | WaterHeaterEntityFeature.OPERATION_MODE
        | WaterHeaterEntityFeature.TARGET_TEMPERATURE
    )
    _attr_native_temperature_unit = UnitOfTemperature.FAHRENHEIT
    # TODO(HA>=2026.11): remove the un-prefixed aliases (_attr_temperature_unit,
    # target_temperature, current_temperature) once 2026.11 is the minimum
    # supported Home Assistant version. Older versions only read those names;
    # newer ones prefer native_* when a class provides both, so no deprecation
    # warning is logged. HA 2026.11+ declares the aliases Final, hence the
    # mypy misc ignores on each. They stop working in 2027.11. See
    # https://developers.home-assistant.io/blog/2026/10/08/water-heater-native-temperature
    _attr_temperature_unit = _attr_native_temperature_unit  # type: ignore[misc]
    _attr_target_temperature_step = float(TEMP_STEP)
    _attr_translation_key = "water_heater"

    def __init__(
        self,
        device: RinnaiDeviceDataUpdateCoordinator,
        valid_temperatures: list[int],
    ) -> None:
        """Initialize the water heater."""
        super().__init__("water_heater", device)
        self._valid_temperatures = valid_temperatures
        self._attr_min_temp = float(valid_temperatures[0])
        self._attr_max_temp = float(valid_temperatures[-1])

    @property
    def current_operation(self) -> str:
        """Return current operation."""
        if self._device.is_heating:
            return STATE_GAS
        elif self._device.is_on:
            return STATE_IDLE
        return STATE_OFF

    @property
    def icon(self) -> str:
        """Return the icon to use for the water heater."""
        return "mdi:water-boiler"

    @property
    def native_target_temperature(self) -> float | None:
        """Return the temperature we try to reach, in Fahrenheit."""
        return self._device.target_temperature

    # TODO(HA>=2026.11): remove, see note on _attr_native_temperature_unit.
    @property  # type: ignore[misc]
    def target_temperature(self) -> float | None:
        """Alias of native_target_temperature for Home Assistant < 2026.11."""
        return self.native_target_temperature

    @property
    def is_away_mode_on(self) -> bool | None:
        """Return whether away mode is on."""
        return self._device.vacation_mode_on

    def _to_system_temperature(self, temp: float | None) -> float | None:
        """Convert a Fahrenheit device reading to the Home Assistant unit system."""
        if temp is None:
            return None
        return round(
            TemperatureConverter.convert(
                temp,
                UnitOfTemperature.FAHRENHEIT,
                self.hass.config.units.temperature_unit,
            ),
            1,
        )

    @property
    def outlet_temperature(self) -> float | None:
        """Return outlet temperature in the system unit."""
        return self._to_system_temperature(self._device.outlet_temperature)

    @property
    def inlet_temperature(self) -> float | None:
        """Return inlet temperature in the system unit."""
        return self._to_system_temperature(self._device.inlet_temperature)

    @property
    def native_current_temperature(self) -> float | None:
        """Return the current temperature, in Fahrenheit."""
        return self._device.current_temperature

    # TODO(HA>=2026.11): remove, see note on _attr_native_temperature_unit.
    @property  # type: ignore[misc]
    def current_temperature(self) -> float | None:
        """Alias of native_current_temperature for Home Assistant < 2026.11."""
        return self.native_current_temperature

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return the optional device state attributes."""
        return {
            "outlet_temperature": self.outlet_temperature,
            "inlet_temperature": self.inlet_temperature,
        }

    async def async_set_temperature(self, **kwargs: Any) -> None:
        """Set the target temperature."""
        target_temp = kwargs.get(ATTR_TEMPERATURE)
        if target_temp is None:
            LOGGER.warning("async_set_temperature called without target temperature")
            return

        # Round to nearest integer for validation (handles Celsius conversions like 40°C = 103.82°F → 104°F)
        target_temp_f: int = round(target_temp)

        # Validate temperature is within valid setpoints
        # If still not valid after rounding, automatically adjust to nearest valid temperature
        if target_temp_f not in self._valid_temperatures:
            # Find the nearest valid temperature (prefer lower if equidistant for safety)
            nearest_temp = min(
                self._valid_temperatures, key=lambda t: (abs(t - target_temp_f), t)
            )

            LOGGER.info(
                "Temperature %s°F is not a valid setpoint, adjusting to nearest valid %s°F on %s",
                target_temp_f,
                nearest_temp,
                self._device.device_name,
            )
            target_temp_f = nearest_temp

        LOGGER.info(
            "Setting target temperature to %s°F on %s",
            target_temp_f,
            self._device.device_name,
        )
        await self._device.async_set_temperature(target_temp_f)
        LOGGER.debug("Temperature update completed for %s", self._device.device_name)

    async def async_turn_away_mode_on(self) -> None:
        """Turn away mode on."""
        LOGGER.info("Enabling away mode on %s", self._device.device_name)
        await self._device.async_enable_vacation_mode()

    async def async_turn_away_mode_off(self) -> None:
        """Turn away mode off."""
        LOGGER.info("Disabling away mode on %s", self._device.device_name)
        await self._device.async_disable_vacation_mode()

    async def async_set_operation_mode(self, operation_mode: str) -> None:
        """Set operation mode (on/off)."""
        LOGGER.info(
            "Setting operation mode to '%s' on %s",
            operation_mode,
            self._device.device_name,
        )
        if operation_mode in (STATE_ON, STATE_GAS):
            await self._device.async_turn_on()
        else:  # STATE_OFF
            await self._device.async_turn_off()

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn on."""
        await self.async_set_operation_mode(STATE_ON)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn off."""
        await self.async_set_operation_mode(STATE_OFF)

    async def async_start_recirculation(self, recirculation_minutes: int = 5) -> None:
        """Start water recirculation via service call."""
        LOGGER.info(
            "Starting recirculation for %d minutes on %s (service call)",
            recirculation_minutes,
            self._device.device_name,
        )
        await self._device.async_start_recirculation(recirculation_minutes)
        # Request coordinator refresh to get updated state from device
        await self.coordinator.async_request_refresh()

    async def async_stop_recirculation(self) -> None:
        """Stop water recirculation."""
        LOGGER.info(
            "Stopping recirculation on %s (service call)", self._device.device_name
        )
        await self._device.async_stop_recirculation()
        # Request coordinator refresh to get updated state from device
        await self.coordinator.async_request_refresh()
