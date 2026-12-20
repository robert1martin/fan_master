"""Select entities of the Fan Master fan controllers."""

from homeassistant.components.select import SelectEntity, SelectEntityDescription
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import OPERATING_MODES, REG_OPERATING_MODE
from .coordinator import FanMasterConfigEntry, FanMasterCoordinator
from .entity import FanMasterSlaveEntity, async_setup_slave_entities

PARALLEL_UPDATES = 1

OPERATING_MODE_DESCRIPTION = SelectEntityDescription(
    key="operating_mode",
    translation_key="operating_mode",
    options=OPERATING_MODES,
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: FanMasterConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the select entities."""
    async_setup_slave_entities(
        entry,
        async_add_entities,
        lambda coordinator, slave_id: [FanMasterOperatingMode(coordinator, slave_id)],
    )


class FanMasterOperatingMode(FanMasterSlaveEntity, SelectEntity):
    """Operating mode of a fan controller."""

    def __init__(self, coordinator: FanMasterCoordinator, slave_id: int) -> None:
        """Initialize the select entity."""
        super().__init__(coordinator, slave_id, OPERATING_MODE_DESCRIPTION.key)
        self.entity_description = OPERATING_MODE_DESCRIPTION

    @property
    def current_option(self) -> str | None:
        """Return the operating mode."""
        slave = self.slave
        if slave is None or slave.operating_mode is None:
            return None
        return OPERATING_MODES[slave.operating_mode]

    async def async_select_option(self, option: str) -> None:
        """Set the operating mode."""
        await self.coordinator.async_write_slave(
            self.slave_id, REG_OPERATING_MODE, OPERATING_MODES.index(option)
        )
