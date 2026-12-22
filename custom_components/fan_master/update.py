"""Firmware (application) update entities of the Fan Master and its fan controllers."""

from __future__ import annotations

import asyncio
import logging
import time
from datetime import datetime
from typing import Any

from homeassistant.components.update import (
    UpdateDeviceClass,
    UpdateEntity,
    UpdateEntityFeature,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import DOMAIN, expected_ecu_id
from .coordinator import FanMasterConfigEntry, FanMasterCoordinator
from .diag import DiagBusyError, DiagError
from .diag.fwstore import compare_versions, newest_firmware
from .diag.heded import FirmwareFileError
from .diag_manager import get_diag_manager
from .entity import FanMasterEntity, FanMasterSlaveEntity, async_setup_slave_entities
from .firmware_jobs import (
    SIGNAL_FIRMWARE_CHANGED,
    BootloaderMismatchError,
    async_flash,
    async_list_firmware,
)

_LOGGER = logging.getLogger(__name__)

PARALLEL_UPDATES = 1
REFRESH_INTERVAL = 60.0
_CACHE_KEY = f"{DOMAIN}_update_fw_cache"


class _FirmwareCache:
    """Stored firmware lists per ECU id, shared by all update entities."""

    def __init__(self) -> None:
        self._data: dict[int, tuple[float, list[dict[str, Any]]]] = {}
        self._locks: dict[int, asyncio.Lock] = {}

    def invalidate(self) -> None:
        self._data.clear()

    async def get(
        self, hass: HomeAssistant, ecu_id: int, max_age: float = REFRESH_INTERVAL
    ) -> list[dict[str, Any]]:
        async with self._locks.setdefault(ecu_id, asyncio.Lock()):
            cached = self._data.get(ecu_id)
            if cached is not None and time.monotonic() - cached[0] < max_age:
                return cached[1]
            files = await async_list_firmware(hass, ecu_id)
            self._data[ecu_id] = (time.monotonic(), files)
            return files


def _cache(hass: HomeAssistant) -> _FirmwareCache:
    return hass.data.setdefault(_CACHE_KEY, _FirmwareCache())


async def async_setup_entry(
    hass: HomeAssistant,
    entry: FanMasterConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the firmware update entities."""
    coordinator = entry.runtime_data
    async_add_entities([FanMasterFirmwareUpdate(coordinator)])
    async_setup_slave_entities(
        entry,
        async_add_entities,
        lambda coordinator, slave_id: [
            FanMasterSlaveFirmwareUpdate(coordinator, slave_id)
        ],
    )


class _FirmwareUpdateMixin:
    """Shared behaviour of the master and slave update entity."""

    _attr_device_class = UpdateDeviceClass.FIRMWARE
    _attr_entity_category = EntityCategory.CONFIG
    _attr_translation_key = "firmware"
    _attr_supported_features = (
        UpdateEntityFeature.INSTALL | UpdateEntityFeature.PROGRESS
    )

    coordinator: FanMasterCoordinator
    hass: HomeAssistant
    device: int
    _files: list[dict[str, Any]]
    _last_refresh: float

    def _init_firmware(self, device: int) -> None:
        self.device = device
        self._files = []
        self._last_refresh = 0.0
        self._refreshing = False

    def _installed(self) -> str | None:
        raise NotImplementedError

    @property
    def installed_version(self) -> str | None:
        """Application version reported over Modbus."""
        return self._installed()

    @property
    def _newest(self) -> dict[str, Any] | None:
        return newest_firmware(self._files)

    def _fbl_conflict(self) -> tuple[str, str] | None:
        """(installed, file) bootloader versions if the newest file's differs."""
        newest = self._newest
        file_fbl = newest.get("fbl_version") if newest else None
        if not file_fbl:
            return None
        cached = get_diag_manager(self.hass).cached_identification(
            self.coordinator.config_entry.entry_id, self.device
        )
        installed_fbl = ((cached or {}).get("info") or {}).get("fbl_version")
        if installed_fbl and installed_fbl != file_fbl:
            return installed_fbl, file_fbl
        return None

    @property
    def latest_version(self) -> str | None:
        """Newest stored application version, never older than the installed one.

        A file with a different bootloader than the device's is not offered.
        """
        installed = self._installed()
        newest = self._newest
        if newest is None or installed is None:
            return installed
        if self._fbl_conflict() is not None:
            return installed
        if compare_versions(newest["appl_version"], installed) != "newer":
            return installed
        return newest["appl_version"]

    @property
    def release_summary(self) -> str | None:
        """Application version and build date of the offered file."""
        newest = self._newest
        if newest is not None and (conflict := self._fbl_conflict()) is not None:
            if compare_versions(newest["appl_version"], self._installed()) == "newer":
                return (
                    f"Bootloader update required ({conflict[0]} → {conflict[1]})"
                    " – flash individually in the Fan Master panel"
                )
        if newest is None or self.latest_version != newest["appl_version"]:
            return None
        build = newest.get("appl_build")
        date = ""
        if build:
            try:
                date = f"{datetime.fromisoformat(build):%Y-%m-%d}"
            except ValueError:
                date = str(build)
        return f"APPL {newest['appl_version']}, build {date or '-'}"

    async def async_added_to_hass(self) -> None:
        """Track stored firmware and the progress of flash jobs."""
        await super().async_added_to_hass()
        self.async_on_remove(
            async_dispatcher_connect(
                self.hass, SIGNAL_FIRMWARE_CHANGED, self._on_firmware_changed
            )
        )
        self.async_on_remove(get_diag_manager(self.hass).subscribe(self._on_job_update))
        self._schedule_refresh()

    @callback
    def _on_firmware_changed(self) -> None:
        _cache(self.hass).invalidate()
        self._schedule_refresh(force=True)

    @callback
    def _schedule_refresh(self, force: bool = False) -> None:
        if self._refreshing:
            return
        if not force and time.monotonic() - self._last_refresh < REFRESH_INTERVAL:
            return
        self._refreshing = True
        self.hass.async_create_background_task(
            self._async_refresh_files(), f"{DOMAIN}_update_refresh"
        )

    async def _async_refresh_files(self) -> None:
        try:
            self._files = await _cache(self.hass).get(
                self.hass, expected_ecu_id(self.device)
            )
        except (OSError, ValueError):
            _LOGGER.debug("Could not list stored firmware", exc_info=True)
        finally:
            self._last_refresh = time.monotonic()
            self._refreshing = False
        self.async_write_ha_state()

    @callback
    def _handle_coordinator_update(self) -> None:
        self._schedule_refresh()
        super()._handle_coordinator_update()

    @callback
    def _on_job_update(self, job: dict[str, Any] | None) -> None:
        if job is None and self.hass is not None and not self._attr_in_progress:
            # an identification may have refreshed the cached bootloader version
            self.async_write_ha_state()
            return
        mine = (
            job is not None
            and job.get("kind") == "flash"
            and job.get("device") == self.device
            and job.get("entry_id") == self.coordinator.config_entry.entry_id
        )
        if mine:
            assert job is not None
            progress = job.get("progress")
            self._attr_in_progress = True
            self._attr_update_percentage = (
                None if progress is None else max(0, min(100, int(progress)))
            )
        elif self._attr_in_progress:
            self._attr_in_progress = False
            self._attr_update_percentage = None
        else:
            return
        if self.hass is not None:
            self.async_write_ha_state()

    async def async_install(
        self, version: str | None, backup: bool, **kwargs: Any
    ) -> None:
        """Flash the application (never the bootloader), parameters are migrated."""
        files = await _cache(self.hass).get(
            self.hass, expected_ecu_id(self.device), max_age=0
        )
        if version is None:
            chosen = newest_firmware(files)
        else:
            chosen = next((f for f in files if f.get("appl_version") == version), None)
        if chosen is None:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="diag_failed",
                translation_placeholders={"error": "firmware file not found"},
            )
        try:
            await async_flash(
                self.hass,
                self.coordinator.config_entry,
                self.device,
                chosen["filename"],
                include_fbl=False,
                allow_downgrade=False,
                require_matching_fbl=True,
            )
        except BootloaderMismatchError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="bootloader_mismatch",
                translation_placeholders={
                    "installed": str(err.installed),
                    "file": str(err.file),
                },
            ) from err
        except DiagBusyError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="diag_port_busy"
            ) from err
        except (DiagError, FirmwareFileError, TimeoutError) as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="diag_failed",
                translation_placeholders={"error": str(err)},
            ) from err
        await self.coordinator.async_request_refresh()


class FanMasterFirmwareUpdate(_FirmwareUpdateMixin, FanMasterEntity, UpdateEntity):
    """Application update of the Fan Master."""

    def __init__(self, coordinator: FanMasterCoordinator) -> None:
        """Initialize the entity."""
        FanMasterEntity.__init__(self, coordinator, "firmware")
        self._init_firmware(0)

    def _installed(self) -> str | None:
        return self.coordinator.data.master.appl_version


class FanMasterSlaveFirmwareUpdate(
    _FirmwareUpdateMixin, FanMasterSlaveEntity, UpdateEntity
):
    """Application update of one fan controller."""

    def __init__(self, coordinator: FanMasterCoordinator, slave_id: int) -> None:
        """Initialize the entity."""
        FanMasterSlaveEntity.__init__(self, coordinator, slave_id, "firmware")
        self._init_firmware(slave_id)

    def _installed(self) -> str | None:
        slave = self.slave
        return slave.sw_version if slave else None
