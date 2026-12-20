"""Binary sensors of the Fan Master and its fan controllers."""

from collections.abc import Callable
from dataclasses import dataclass

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .api import MasterData, SlaveData
from .coordinator import FanMasterConfigEntry, FanMasterCoordinator
from .entity import FanMasterEntity, FanMasterSlaveEntity, async_setup_slave_entities

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class FanMasterBinarySensorDescription(BinarySensorEntityDescription):
    """Describes a binary sensor of the master."""

    value_fn: Callable[[MasterData], bool]


@dataclass(frozen=True, kw_only=True)
class FanMasterSlaveBinarySensorDescription(BinarySensorEntityDescription):
    """Describes a binary sensor of a slave."""

    value_fn: Callable[[SlaveData], bool]
    available_on_timeout: bool = False
    value_if_unreadable: bool | None = None


MASTER_BINARY_SENSORS: tuple[FanMasterBinarySensorDescription, ...] = (
    FanMasterBinarySensorDescription(
        key="dtc",
        translation_key="dtc",
        device_class=BinarySensorDeviceClass.PROBLEM,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda data: data.dtc,
    ),
    FanMasterBinarySensorDescription(
        key="cooling_locked",
        translation_key="cooling_locked",
        value_fn=lambda data: data.cooling_locked,
    ),
    FanMasterBinarySensorDescription(
        key="dataset_implausible",
        translation_key="dataset_implausible",
        device_class=BinarySensorDeviceClass.PROBLEM,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda data: not data.dataset_plausible,
    ),
)

SLAVE_BINARY_SENSORS: tuple[FanMasterSlaveBinarySensorDescription, ...] = (
    FanMasterSlaveBinarySensorDescription(
        key="window_open",
        translation_key="window_open",
        device_class=BinarySensorDeviceClass.WINDOW,
        value_fn=lambda data: data.window_open,
    ),
    FanMasterSlaveBinarySensorDescription(
        key="dtc",
        translation_key="dtc",
        device_class=BinarySensorDeviceClass.PROBLEM,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda data: data.dtc,
    ),
    FanMasterSlaveBinarySensorDescription(
        key="sleep",
        translation_key="sleep",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda data: data.sleep,
    ),
    FanMasterSlaveBinarySensorDescription(
        key="connectivity",
        translation_key="connectivity",
        device_class=BinarySensorDeviceClass.CONNECTIVITY,
        entity_category=EntityCategory.DIAGNOSTIC,
        available_on_timeout=True,
        value_if_unreadable=False,
        value_fn=lambda data: not data.comm_timeout,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: FanMasterConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the binary sensors."""
    coordinator = entry.runtime_data
    async_add_entities(
        FanMasterBinarySensor(coordinator, description)
        for description in MASTER_BINARY_SENSORS
    )
    async_setup_slave_entities(
        entry,
        async_add_entities,
        lambda coordinator, slave_id: (
            FanMasterSlaveBinarySensor(coordinator, slave_id, description)
            for description in SLAVE_BINARY_SENSORS
        ),
    )


class FanMasterBinarySensor(FanMasterEntity, BinarySensorEntity):
    """Binary sensor of the master."""

    entity_description: FanMasterBinarySensorDescription

    def __init__(
        self,
        coordinator: FanMasterCoordinator,
        description: FanMasterBinarySensorDescription,
    ) -> None:
        """Initialize the binary sensor."""
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def is_on(self) -> bool:
        """Return the state."""
        return self.entity_description.value_fn(self.coordinator.data.master)


class FanMasterSlaveBinarySensor(FanMasterSlaveEntity, BinarySensorEntity):
    """Binary sensor of a slave."""

    entity_description: FanMasterSlaveBinarySensorDescription

    def __init__(
        self,
        coordinator: FanMasterCoordinator,
        slave_id: int,
        description: FanMasterSlaveBinarySensorDescription,
    ) -> None:
        """Initialize the binary sensor."""
        super().__init__(coordinator, slave_id, description.key)
        self.entity_description = description
        self._available_on_timeout = description.available_on_timeout

    @property
    def is_on(self) -> bool | None:
        """Return the state."""
        if (slave := self.slave) is None:
            return self.entity_description.value_if_unreadable
        return self.entity_description.value_fn(slave)
