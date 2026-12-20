"""Base entities for the Fan Master integration."""

from collections.abc import Callable, Iterable

from homeassistant.core import callback
from homeassistant.helpers.entity import Entity
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .api import SlaveData
from .coordinator import FanMasterConfigEntry, FanMasterCoordinator


class FanMasterEntity(CoordinatorEntity[FanMasterCoordinator]):
    """Entity of the Fan Master itself."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: FanMasterCoordinator, key: str) -> None:
        """Initialize the entity."""
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.master_id}_{key}"
        self._attr_device_info = coordinator.master_device_info


class FanMasterSlaveEntity(CoordinatorEntity[FanMasterCoordinator]):
    """Entity of one slave (fan controller)."""

    _attr_has_entity_name = True
    _available_on_timeout = False

    def __init__(
        self, coordinator: FanMasterCoordinator, slave_id: int, key: str
    ) -> None:
        """Initialize the entity."""
        super().__init__(coordinator)
        self.slave_id = slave_id
        self._attr_unique_id = f"{coordinator.master_id}_slave_{slave_id}_{key}"
        self._attr_device_info = coordinator.slave_device_info(slave_id)

    @property
    def slave(self) -> SlaveData | None:
        """Return the latest data of the slave, None if it could not be read."""
        return self.coordinator.data.slaves.get(self.slave_id)

    @property
    def available(self) -> bool:
        """Return if the slave is reachable and reports valid data."""
        if not super().available:
            return False
        if self._available_on_timeout:
            return True
        slave = self.slave
        return slave is not None and not slave.comm_timeout


@callback
def async_setup_slave_entities(
    entry: FanMasterConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
    factory: Callable[[FanMasterCoordinator, int], Iterable[Entity]],
) -> None:
    """Add entities of every coded slave, now and whenever a new slave is coded."""
    coordinator = entry.runtime_data
    added: set[int] = set()

    @callback
    def _async_add_new_slaves() -> None:
        new = sorted(coordinator.known_slaves - added)
        if not new:
            return
        added.update(new)
        async_add_entities(
            entity for slave_id in new for entity in factory(coordinator, slave_id)
        )

    _async_add_new_slaves()
    entry.async_on_unload(coordinator.async_add_listener(_async_add_new_slaves))
