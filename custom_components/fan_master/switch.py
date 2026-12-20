"""Switch entities of the Fan Master fan controllers."""

from typing import Any

from homeassistant.components.switch import SwitchEntity, SwitchEntityDescription
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import REG_DEBUG_MODE
from .coordinator import FanMasterConfigEntry, FanMasterCoordinator
from .entity import FanMasterSlaveEntity, async_setup_slave_entities

PARALLEL_UPDATES = 1

DEBUG_MODE_DESCRIPTION = SwitchEntityDescription(
    key="debug_mode",
    translation_key="debug_mode",
    entity_category=EntityCategory.CONFIG,
    entity_registry_enabled_default=False,
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: FanMasterConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the switch entities."""
    async_setup_slave_entities(
        entry,
        async_add_entities,
        lambda coordinator, slave_id: [FanMasterDebugSwitch(coordinator, slave_id)],
    )


class FanMasterDebugSwitch(FanMasterSlaveEntity, SwitchEntity):
    """Debug mode of a fan controller."""

    def __init__(self, coordinator: FanMasterCoordinator, slave_id: int) -> None:
        """Initialize the switch."""
        super().__init__(coordinator, slave_id, DEBUG_MODE_DESCRIPTION.key)
        self.entity_description = DEBUG_MODE_DESCRIPTION

    @property
    def is_on(self) -> bool | None:
        """Return if debug mode is active."""
        slave = self.slave
        return slave.debug_mode if slave else None

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Enable debug mode."""
        await self.coordinator.async_write_slave(self.slave_id, REG_DEBUG_MODE, 1)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Disable debug mode."""
        await self.coordinator.async_write_slave(self.slave_id, REG_DEBUG_MODE, 0)
