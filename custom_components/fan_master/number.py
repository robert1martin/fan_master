"""Number entities of the Fan Master fan controllers."""

from homeassistant.components.number import (
    NumberEntity,
    NumberEntityDescription,
    NumberMode,
)
from homeassistant.const import PERCENTAGE
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import REG_BOOST_LEVEL
from .coordinator import FanMasterConfigEntry, FanMasterCoordinator
from .entity import FanMasterSlaveEntity, async_setup_slave_entities

PARALLEL_UPDATES = 1

BOOST_LEVEL_DESCRIPTION = NumberEntityDescription(
    key="boost_level",
    translation_key="boost_level",
    native_min_value=0,
    native_max_value=100,
    native_step=1,
    native_unit_of_measurement=PERCENTAGE,
    mode=NumberMode.SLIDER,
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: FanMasterConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the number entities."""
    async_setup_slave_entities(
        entry,
        async_add_entities,
        lambda coordinator, slave_id: [FanMasterBoostLevel(coordinator, slave_id)],
    )


class FanMasterBoostLevel(FanMasterSlaveEntity, NumberEntity):
    """Fan speed used while boost is active."""

    def __init__(self, coordinator: FanMasterCoordinator, slave_id: int) -> None:
        """Initialize the number entity."""
        super().__init__(coordinator, slave_id, BOOST_LEVEL_DESCRIPTION.key)
        self.entity_description = BOOST_LEVEL_DESCRIPTION

    @property
    def native_value(self) -> float | None:
        """Return the boost level."""
        slave = self.slave
        return slave.boost_level if slave else None

    async def async_set_native_value(self, value: float) -> None:
        """Set the boost level."""
        await self.coordinator.async_write_slave(
            self.slave_id, REG_BOOST_LEVEL, int(value)
        )
