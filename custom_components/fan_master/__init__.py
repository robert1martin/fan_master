"""The Fan Master integration."""

import logging

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.typing import ConfigType

from .const import DOMAIN
from .coordinator import (
    FanMasterConfigEntry,
    FanMasterCoordinator,
    slave_identifier,
    slave_name,
)
from .diag_manager import DiagManager
from .panel import async_register_panel
from .services import async_setup_services
from .websocket import async_register_websocket

_LOGGER = logging.getLogger(__name__)

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

PLATFORMS: list[Platform] = [
    Platform.BINARY_SENSOR,
    Platform.CLIMATE,
    Platform.NUMBER,
    Platform.SELECT,
    Platform.SENSOR,
    Platform.SWITCH,
    Platform.UPDATE,
]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Set up the integration (services are registered once per HA instance)."""
    async_setup_services(hass)
    hass.data[f"{DOMAIN}_diag"] = DiagManager(hass)
    async_register_websocket(hass)
    await async_register_panel(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: FanMasterConfigEntry) -> bool:
    """Set up a Fan Master from a config entry."""
    coordinator = FanMasterCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator

    dr.async_get(hass).async_get_or_create(
        config_entry_id=entry.entry_id, **coordinator.master_device_info
    )
    _async_sync_devices(hass, entry, coordinator)
    entry.async_on_unload(
        coordinator.async_add_listener(
            lambda: _async_sync_devices(hass, entry, coordinator)
        )
    )

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: FanMasterConfigEntry) -> bool:
    """Unload a config entry."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        entry.runtime_data.client.close()
    return unload_ok


async def async_migrate_entry(hass: HomeAssistant, entry: FanMasterConfigEntry) -> bool:
    """Reject entries created by the previous (version 1) integration."""
    if entry.version < 2:
        _LOGGER.error(
            "Fan Master config entry '%s' was created by an older version and "
            "cannot be migrated, please remove it and add the device again",
            entry.title,
        )
        ir.async_create_issue(
            hass,
            DOMAIN,
            f"legacy_entry_{entry.entry_id}",
            is_fixable=False,
            severity=ir.IssueSeverity.ERROR,
            translation_key="legacy_entry",
            translation_placeholders={"title": entry.title},
        )
        return False
    return True


async def async_remove_entry(hass: HomeAssistant, entry: FanMasterConfigEntry) -> None:
    """Remove the repair issue of a removed legacy entry."""
    ir.async_delete_issue(hass, DOMAIN, f"legacy_entry_{entry.entry_id}")


async def async_remove_config_entry_device(
    hass: HomeAssistant,
    entry: FanMasterConfigEntry,
    device_entry: dr.DeviceEntry,
) -> bool:
    """Allow removal of a slave device only if the slave is no longer coded."""
    if not hasattr(entry, "runtime_data"):
        return True
    coordinator = entry.runtime_data
    for slave_id in coordinator.known_slaves:
        identifier = (DOMAIN, slave_identifier(coordinator.master_id, slave_id))
        if identifier in device_entry.identifiers:
            return False
    return (DOMAIN, coordinator.master_id) not in device_entry.identifiers


@callback
def _async_sync_devices(
    hass: HomeAssistant,
    entry: FanMasterConfigEntry,
    coordinator: FanMasterCoordinator,
) -> None:
    """Keep device names and firmware versions in the device registry current."""
    device_registry = dr.async_get(hass)
    data = coordinator.data

    if master := device_registry.async_get_device(
        identifiers={(DOMAIN, coordinator.master_id)}
    ):
        if master.sw_version != data.master.appl_version:
            device_registry.async_update_device(
                master.id, sw_version=data.master.appl_version
            )

    for slave_id in coordinator.known_slaves:
        device = device_registry.async_get_device(
            identifiers={(DOMAIN, slave_identifier(coordinator.master_id, slave_id))}
        )
        if device is None:
            continue
        updates: dict[str, str] = {}
        name = slave_name(data.master, slave_id)
        if device.name != name and device.name_by_user is None:
            updates["name"] = name
        if (
            (slave := data.slaves.get(slave_id))
            and slave.sw_version
            and device.sw_version != slave.sw_version
        ):
            updates["sw_version"] = slave.sw_version
        if updates:
            device_registry.async_update_device(device.id, **updates)
