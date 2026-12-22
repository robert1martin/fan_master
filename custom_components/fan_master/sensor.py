"""Sensors of the Fan Master and its fan controllers."""

from collections.abc import Callable
from dataclasses import dataclass

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import (
    PERCENTAGE,
    REVOLUTIONS_PER_MINUTE,
    SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
    EntityCategory,
    UnitOfTemperature,
    UnitOfTime,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .api import MasterData, SlaveData
from .const import ACTIVE_MODES, FAN_COUNT
from .coordinator import FanMasterConfigEntry, FanMasterCoordinator
from .entity import FanMasterEntity, FanMasterSlaveEntity, async_setup_slave_entities

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class FanMasterSensorDescription(SensorEntityDescription):
    """Describes a sensor of the master."""

    value_fn: Callable[[MasterData], str | float | int | None]


@dataclass(frozen=True, kw_only=True)
class FanMasterSlaveSensorDescription(SensorEntityDescription):
    """Describes a sensor of a slave."""

    value_fn: Callable[[SlaveData], str | float | int | None]
    available_fn: Callable[[SlaveData], bool] = lambda _: True
    available_on_timeout: bool = False
    # Link statistics registers exist from master firmware 0.10.0 on
    requires_link_stats: bool = False


LINK_STATS_MIN_MASTER_VERSION = (0, 10, 0)


def _master_has_link_stats(coordinator: FanMasterCoordinator) -> bool:
    try:
        version = tuple(int(x) for x in coordinator.data.master.appl_version.split("."))
    except (AttributeError, ValueError):
        return False
    return version >= LINK_STATS_MIN_MASTER_VERSION


MASTER_SENSORS: tuple[FanMasterSensorDescription, ...] = (
    FanMasterSensorDescription(
        key="fbl_version",
        translation_key="fbl_version",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda data: data.fbl_version,
    ),
    FanMasterSensorDescription(
        key="appl_version",
        translation_key="appl_version",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda data: data.appl_version,
    ),
    FanMasterSensorDescription(
        key="worst_dewpoint",
        translation_key="worst_dewpoint",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        value_fn=lambda data: data.worst_dewpoint,
    ),
    FanMasterSensorDescription(
        key="lowest_supply_temp",
        translation_key="lowest_supply_temp",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        value_fn=lambda data: data.lowest_supply_temp,
    ),
    FanMasterSensorDescription(
        key="coded_slaves",
        translation_key="coded_slaves",
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda data: len(data.coded_slaves),
    ),
)


def _temperature_description(
    key: str,
    value_fn: Callable[[SlaveData], float | None],
    *,
    enabled_default: bool = True,
) -> FanMasterSlaveSensorDescription:
    return FanMasterSlaveSensorDescription(
        key=key,
        translation_key=key,
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        entity_registry_enabled_default=enabled_default,
        value_fn=value_fn,
    )


def _fan_description(index: int) -> FanMasterSlaveSensorDescription:
    return FanMasterSlaveSensorDescription(
        key=f"fan_{index + 1}_rpm",
        translation_key="fan_rpm",
        translation_placeholders={"fan": str(index + 1)},
        native_unit_of_measurement=REVOLUTIONS_PER_MINUTE,
        state_class=SensorStateClass.MEASUREMENT,
        entity_registry_enabled_default=index < 2,
        value_fn=lambda data: data.fan_rpm[index],
        available_fn=lambda data: data.fan_attached[index],
    )


SLAVE_SENSORS: tuple[FanMasterSlaveSensorDescription, ...] = (
    _temperature_description("supply_temp", lambda d: d.supply_temp),
    _temperature_description(
        "supply_temp_raw", lambda d: d.supply_temp_raw, enabled_default=False
    ),
    _temperature_description("return_temp", lambda d: d.return_temp),
    _temperature_description("room_temp", lambda d: d.room_temp),
    FanMasterSlaveSensorDescription(
        key="humidity",
        translation_key="humidity",
        device_class=SensorDeviceClass.HUMIDITY,
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        value_fn=lambda data: data.humidity,
    ),
    _temperature_description("dewpoint", lambda d: d.dewpoint),
    FanMasterSlaveSensorDescription(
        key="fan_speed",
        translation_key="fan_speed",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda data: data.fan_speed,
    ),
    FanMasterSlaveSensorDescription(
        key="active_mode",
        translation_key="active_mode",
        device_class=SensorDeviceClass.ENUM,
        options=ACTIVE_MODES,
        value_fn=lambda data: (
            None if data.active_mode is None else ACTIVE_MODES[data.active_mode]
        ),
    ),
    FanMasterSlaveSensorDescription(
        key="rssi_last",
        translation_key="rssi_last",
        device_class=SensorDeviceClass.SIGNAL_STRENGTH,
        native_unit_of_measurement=SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        available_on_timeout=True,
        value_fn=lambda data: data.rssi_last,
    ),
    FanMasterSlaveSensorDescription(
        key="rssi_filtered",
        translation_key="rssi_filtered",
        device_class=SensorDeviceClass.SIGNAL_STRENGTH,
        native_unit_of_measurement=SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        available_on_timeout=True,
        value_fn=lambda data: data.rssi_filtered,
    ),
    FanMasterSlaveSensorDescription(
        key="lqi",
        translation_key="lqi",
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        available_on_timeout=True,
        value_fn=lambda data: data.lqi,
    ),
    FanMasterSlaveSensorDescription(
        key="link_last_contact",
        translation_key="link_last_contact",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.SECONDS,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=True,
        available_on_timeout=True,
        requires_link_stats=True,
        value_fn=lambda data: data.link.seconds_since_stat if data.link else None,
    ),
    FanMasterSlaveSensorDescription(
        key="link_timeouts",
        translation_key="link_timeouts",
        state_class=SensorStateClass.TOTAL_INCREASING,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=True,
        available_on_timeout=True,
        requires_link_stats=True,
        value_fn=lambda data: data.link.timeouts if data.link else None,
    ),
    FanMasterSlaveSensorDescription(
        key="link_key_mismatch_max",
        translation_key="link_key_mismatch_max",
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=True,
        available_on_timeout=True,
        requires_link_stats=True,
        value_fn=lambda data: data.link.key_mismatch_max if data.link else None,
    ),
    FanMasterSlaveSensorDescription(
        key="link_stat_received",
        translation_key="link_stat_received",
        state_class=SensorStateClass.TOTAL_INCREASING,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        available_on_timeout=True,
        requires_link_stats=True,
        value_fn=lambda data: data.link.stat_received if data.link else None,
    ),
    FanMasterSlaveSensorDescription(
        key="link_ctrl_sent",
        translation_key="link_ctrl_sent",
        state_class=SensorStateClass.TOTAL_INCREASING,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        available_on_timeout=True,
        requires_link_stats=True,
        value_fn=lambda data: data.link.ctrl_sent if data.link else None,
    ),
    FanMasterSlaveSensorDescription(
        key="link_freq_offset_master",
        translation_key="link_freq_offset_master",
        native_unit_of_measurement="kHz",
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=True,
        available_on_timeout=True,
        requires_link_stats=True,
        value_fn=lambda data: (
            data.link.freq_offset_at_master_khz if data.link else None
        ),
    ),
    FanMasterSlaveSensorDescription(
        key="link_freq_offset_slave",
        translation_key="link_freq_offset_slave",
        native_unit_of_measurement="kHz",
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=True,
        available_on_timeout=True,
        requires_link_stats=True,
        value_fn=lambda data: data.link.freq_offset_at_slave_khz if data.link else None,
    ),
    FanMasterSlaveSensorDescription(
        key="sw_version",
        translation_key="sw_version",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda data: data.sw_version,
    ),
    *(_fan_description(index) for index in range(FAN_COUNT)),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: FanMasterConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the sensors."""
    coordinator = entry.runtime_data
    async_add_entities(
        FanMasterSensor(coordinator, description) for description in MASTER_SENSORS
    )
    async_setup_slave_entities(
        entry,
        async_add_entities,
        lambda coordinator, slave_id: (
            FanMasterSlaveSensor(coordinator, slave_id, description)
            for description in SLAVE_SENSORS
            if not description.requires_link_stats
            or _master_has_link_stats(coordinator)
        ),
    )


class FanMasterSensor(FanMasterEntity, SensorEntity):
    """Sensor of the master."""

    entity_description: FanMasterSensorDescription

    def __init__(
        self,
        coordinator: FanMasterCoordinator,
        description: FanMasterSensorDescription,
    ) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> str | float | int | None:
        """Return the sensor value."""
        return self.entity_description.value_fn(self.coordinator.data.master)


class FanMasterSlaveSensor(FanMasterSlaveEntity, SensorEntity):
    """Sensor of a slave."""

    entity_description: FanMasterSlaveSensorDescription

    def __init__(
        self,
        coordinator: FanMasterCoordinator,
        slave_id: int,
        description: FanMasterSlaveSensorDescription,
    ) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator, slave_id, description.key)
        self.entity_description = description
        self._available_on_timeout = description.available_on_timeout

    @property
    def available(self) -> bool:
        """Return if the sensor has a valid source."""
        if not super().available:
            return False
        slave = self.slave
        return slave is not None and self.entity_description.available_fn(slave)

    @property
    def native_value(self) -> str | float | int | None:
        """Return the sensor value."""
        if (slave := self.slave) is None:
            return None
        return self.entity_description.value_fn(slave)
