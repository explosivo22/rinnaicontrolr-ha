"""Support for Rinnai Water Heater Monitor sensors."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import (
    DEGREE,
    SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
    EntityCategory,
    UnitOfElectricCurrent,
    UnitOfFrequency,
    UnitOfTemperature,
    UnitOfVolume,
    UnitOfVolumeFlowRate,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import RinnaiConfigEntry
from .const import DOMAIN, LEGACY_FLOW_UNIT, LOGGER, WATER_FLOW_CONTROL_STATES
from .entity import RinnaiEntity

if TYPE_CHECKING:
    from .device import RinnaiDeviceDataUpdateCoordinator

# Limit concurrent updates per platform
PARALLEL_UPDATES = 1
NO_ERROR_STATE = "no_error"
UNKNOWN_ERROR_STATE = "unknown"

# Error codes already reported as unmapped, so each is only logged once
_LOGGED_UNKNOWN_ERROR_CODES: set[str] = set()


def _error_description_state_key(code: str | None) -> str | None:
    """Convert raw device error code to a translation-safe state key."""
    if code is None:
        return None
    if code.isdigit():
        return str(int(code))
    if code == "LC":
        return "lc"
    if code == "NO CODE":
        return "no_code"
    return code.lower().replace(" ", "_")


# Every state the device can report: Rinnai diagnostic codes plus LC (scale),
# FF (maintenance performed) and NO CODE, with the integration's own states
_ERROR_STATES: list[str] = [
    NO_ERROR_STATE,
    "2",
    "3",
    "10",
    "11",
    "12",
    "14",
    "16",
    "19",
    "32",
    "33",
    "34",
    "41",
    "51",
    "52",
    "55",
    "61",
    "63",
    "65",
    "66",
    "70",
    "71",
    "72",
    "79",
    "lc",
    "ff",
    "no_code",
    UNKNOWN_ERROR_STATE,
]

ERROR_DESCRIPTION_STATES: list[str] = _ERROR_STATES
ERROR_CODE_STATES: list[str] = _ERROR_STATES


@dataclass(frozen=True, kw_only=True)
class RinnaiSensorEntityDescription(SensorEntityDescription):
    """Describes a Rinnai sensor entity."""

    # value_fn may return numeric or string values depending on the sensor
    value_fn: Callable[[RinnaiDeviceDataUpdateCoordinator], float | str | None]
    value_multiplier: float = 1.0
    round_digits: int = 1
    # Whether this is a diagnostic sensor (less commonly used)
    is_diagnostic: bool = False
    # Whether to disable this entity by default
    disabled_by_default: bool = False
    # Unit suggested at first registration when HA uses the metric system
    metric_suggested_unit: str | None = None


SENSOR_DESCRIPTIONS: tuple[RinnaiSensorEntityDescription, ...] = (
    RinnaiSensorEntityDescription(
        key="outlet_temperature",
        translation_key="outlet_temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTemperature.FAHRENHEIT,
        value_fn=lambda device: device.outlet_temperature,
    ),
    RinnaiSensorEntityDescription(
        key="inlet_temperature",
        translation_key="inlet_temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTemperature.FAHRENHEIT,
        value_fn=lambda device: device.inlet_temperature,
    ),
    RinnaiSensorEntityDescription(
        key="water_flow_rate",
        translation_key="water_flow_rate",
        icon="mdi:gauge",
        device_class=SensorDeviceClass.VOLUME_FLOW_RATE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfVolumeFlowRate.GALLONS_PER_MINUTE,
        metric_suggested_unit=UnitOfVolumeFlowRate.LITERS_PER_MINUTE,
        value_fn=lambda device: device.water_flow_rate,
        value_multiplier=0.1,
    ),
    RinnaiSensorEntityDescription(
        key="combustion_cycles",
        translation_key="combustion_cycles",
        icon="mdi:fire-circle",
        state_class=SensorStateClass.TOTAL_INCREASING,
        native_unit_of_measurement="cycles",
        value_fn=lambda device: device.combustion_cycles,
        value_multiplier=100.0,
        round_digits=0,
        is_diagnostic=True,
        disabled_by_default=True,
    ),
    RinnaiSensorEntityDescription(
        key="operation_hours",
        translation_key="operation_hours",
        icon="mdi:home-lightning-bolt-outline",
        state_class=SensorStateClass.TOTAL_INCREASING,
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement="h",
        value_fn=lambda device: device.operation_hours,
        value_multiplier=100.0,
        round_digits=0,
        is_diagnostic=True,
    ),
    RinnaiSensorEntityDescription(
        key="pump_hours",
        translation_key="pump_hours",
        icon="mdi:pump",
        state_class=SensorStateClass.TOTAL_INCREASING,
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement="h",
        value_fn=lambda device: device.pump_hours,
        value_multiplier=100.0,
        round_digits=0,
        is_diagnostic=True,
    ),
    RinnaiSensorEntityDescription(
        key="pump_cycles",
        translation_key="pump_cycles",
        icon="mdi:heat-pump-outline",
        state_class=SensorStateClass.TOTAL_INCREASING,
        native_unit_of_measurement="cycles",
        value_fn=lambda device: device.pump_cycles,
        value_multiplier=100.0,
        round_digits=0,
        is_diagnostic=True,
        disabled_by_default=True,
    ),
    RinnaiSensorEntityDescription(
        key="fan_current",
        translation_key="fan_current",
        icon="mdi:fan-auto",
        state_class=SensorStateClass.MEASUREMENT,
        device_class=SensorDeviceClass.CURRENT,
        native_unit_of_measurement=UnitOfElectricCurrent.MILLIAMPERE,
        value_fn=lambda device: device.fan_current,
        value_multiplier=10.0,
        is_diagnostic=True,
        disabled_by_default=True,
    ),
    RinnaiSensorEntityDescription(
        key="fan_frequency",
        translation_key="fan_frequency",
        icon="mdi:fan-chevron-up",
        state_class=SensorStateClass.MEASUREMENT,
        device_class=SensorDeviceClass.FREQUENCY,
        native_unit_of_measurement=UnitOfFrequency.HERTZ,
        value_fn=lambda device: device.fan_frequency,
        is_diagnostic=True,
        disabled_by_default=True,
    ),
    RinnaiSensorEntityDescription(
        key="water_flow_control_position",
        translation_key="water_flow_control_position",
        icon="mdi:valve",
        device_class=SensorDeviceClass.ENUM,
        options=list(WATER_FLOW_CONTROL_STATES.values()),
        value_fn=lambda device: device.water_flow_control_position,
        is_diagnostic=True,
        disabled_by_default=True,
    ),
    RinnaiSensorEntityDescription(
        key="heat_exchanger_outlet_temperature",
        translation_key="heat_exchanger_outlet_temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTemperature.FAHRENHEIT,
        value_fn=lambda device: device.heat_exchanger_outlet_temperature,
        is_diagnostic=True,
        disabled_by_default=True,
    ),
    RinnaiSensorEntityDescription(
        key="bypass_servo_position",
        translation_key="bypass_servo_position",
        icon="mdi:cog-transfer",
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=DEGREE,
        value_fn=lambda device: device.bypass_servo_position,
        is_diagnostic=True,
        disabled_by_default=True,
    ),
    RinnaiSensorEntityDescription(
        key="outdoor_antifreeze_temperature",
        translation_key="outdoor_antifreeze_temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTemperature.FAHRENHEIT,
        value_fn=lambda device: device.outdoor_antifreeze_temperature,
        is_diagnostic=True,
        disabled_by_default=True,
    ),
    RinnaiSensorEntityDescription(
        key="exhaust_temperature",
        translation_key="exhaust_temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTemperature.FAHRENHEIT,
        value_fn=lambda device: device.exhaust_temperature,
        is_diagnostic=True,
        disabled_by_default=True,
    ),
    RinnaiSensorEntityDescription(
        key="error_code",
        translation_key="error_code",
        icon="mdi:alert-circle-outline",
        device_class=SensorDeviceClass.ENUM,
        options=ERROR_CODE_STATES,
        value_fn=lambda device: _error_description_state_key(device.error_code),
        is_diagnostic=True,
        disabled_by_default=True,
    ),
    RinnaiSensorEntityDescription(
        key="error_description",
        translation_key="error_description",
        icon="mdi:alert-circle-outline",
        device_class=SensorDeviceClass.ENUM,
        options=ERROR_DESCRIPTION_STATES,
        value_fn=lambda device: _error_description_state_key(device.error_code),
        is_diagnostic=True,
        disabled_by_default=True,
    ),
    RinnaiSensorEntityDescription(
        key="wifi_ssid",
        translation_key="wifi_ssid",
        icon="mdi:wifi",
        value_fn=lambda device: device.wifi_ssid,
        is_diagnostic=True,
        disabled_by_default=True,
    ),
    RinnaiSensorEntityDescription(
        key="wifi_signal_strength",
        translation_key="wifi_signal_strength",
        device_class=SensorDeviceClass.SIGNAL_STRENGTH,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
        value_fn=lambda device: device.wifi_signal_strength,
        round_digits=0,
        is_diagnostic=True,
        disabled_by_default=True,
    ),
    RinnaiSensorEntityDescription(
        key="wifi_channel_frequency",
        translation_key="wifi_channel_frequency",
        device_class=SensorDeviceClass.FREQUENCY,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfFrequency.MEGAHERTZ,
        value_fn=lambda device: device.wifi_channel_frequency,
        round_digits=0,
        is_diagnostic=True,
        disabled_by_default=True,
    ),
)


async def _async_relabel_legacy_flow_statistics(
    hass: HomeAssistant, entity_id: str
) -> None:
    """Relabel flow statistics recorded as legacy "gpm" to gal/min.

    Before 2.4.0 the flow sensor had no device class and the unit "gpm", which
    Home Assistant cannot convert. Statistics for the new unit would otherwise be
    suppressed. The values are identical (1 gpm = 1 gal/min), so only the unit
    label is rewritten.
    """
    if "recorder" not in hass.config.components:
        return

    from functools import partial

    from homeassistant.components.recorder import get_instance
    from homeassistant.components.recorder.statistics import (
        async_update_statistics_metadata,
        get_metadata,
    )
    from homeassistant.exceptions import HomeAssistantError
    from homeassistant.util.unit_conversion import VolumeFlowRateConverter

    try:
        metadatas = await get_instance(hass).async_add_executor_job(
            partial(get_metadata, hass, statistic_ids={entity_id})
        )
        if (
            entity_id not in metadatas
            or metadatas[entity_id][1]["unit_of_measurement"] != LEGACY_FLOW_UNIT
        ):
            return
        async_update_statistics_metadata(
            hass,
            entity_id,
            new_unit_class=VolumeFlowRateConverter.UNIT_CLASS,
            new_unit_of_measurement=UnitOfVolumeFlowRate.GALLONS_PER_MINUTE,
        )
    except HomeAssistantError as err:
        LOGGER.warning(
            "Could not relabel legacy flow statistics for %s: %s", entity_id, err
        )
    else:
        LOGGER.info("Relabelled legacy flow statistics for %s to gal/min", entity_id)


async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: RinnaiConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the Rinnai sensors from config entry."""
    # Store callback for dynamic device support
    from homeassistant.const import Platform

    config_entry.runtime_data.entity_adders[Platform.SENSOR] = async_add_entities

    # Fix legacy statistics before the first gal/min state is recorded
    registry = er.async_get(hass)
    for device in config_entry.runtime_data.devices:
        if flow_entity_id := registry.async_get_entity_id(
            Platform.SENSOR, DOMAIN, f"{device.id}_water_flow_rate"
        ):
            await _async_relabel_legacy_flow_statistics(hass, flow_entity_id)

    entities: list[RinnaiSensor] = [
        RinnaiSensor(device, description)
        for device in config_entry.runtime_data.devices
        for description in SENSOR_DESCRIPTIONS
    ]
    async_add_entities(entities)


class RinnaiSensor(RinnaiEntity, SensorEntity):
    """Rinnai sensor entity."""

    entity_description: RinnaiSensorEntityDescription

    @property
    def suggested_unit_of_measurement(self) -> str | None:
        """Suggest the metric unit on first registration when HA is metric."""
        if (
            self.entity_description.metric_suggested_unit
            and self.hass.config.units.volume_unit == UnitOfVolume.LITERS
        ):
            return self.entity_description.metric_suggested_unit
        return super().suggested_unit_of_measurement

    def __init__(
        self,
        device: RinnaiDeviceDataUpdateCoordinator,
        description: RinnaiSensorEntityDescription,
    ) -> None:
        """Initialize the sensor."""
        super().__init__(description.key, device)
        self.entity_description = description

        # Set entity category for diagnostic sensors
        if description.is_diagnostic:
            self._attr_entity_category = EntityCategory.DIAGNOSTIC

        # Disable noisy sensors by default
        if description.disabled_by_default:
            self._attr_entity_registry_enabled_default = False

    @property
    def native_value(self) -> float | str | None:
        """Return the sensor value."""
        value = self.entity_description.value_fn(self._device)
        if (
            self.entity_description.key in {"error_code", "error_description"}
            and value is None
        ):
            return NO_ERROR_STATE
        options = self.entity_description.options
        if options is not None and value not in options:
            # An unmapped error code must not raise in the ENUM sensor
            if value not in _LOGGED_UNKNOWN_ERROR_CODES:
                _LOGGED_UNKNOWN_ERROR_CODES.add(str(value))
                LOGGER.warning(
                    "Unrecognized Rinnai error code '%s'; please report it at "
                    "https://github.com/explosivo22/rinnaicontrolr-ha/issues",
                    value,
                )
            return UNKNOWN_ERROR_STATE
        if value is None:
            return None
        # If numeric, apply multiplier and rounding
        if isinstance(value, (int, float)):
            adjusted_value = value * self.entity_description.value_multiplier
            if self.entity_description.round_digits == 0:
                return round(adjusted_value)
            return round(adjusted_value, self.entity_description.round_digits)

        # Otherwise return raw value (e.g., strings for diagnostic fields)
        return value
