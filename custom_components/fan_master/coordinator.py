"""Data update coordinator for the Fan Master."""

import logging
from dataclasses import dataclass, field
from datetime import timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_PORT, CONF_SCAN_INTERVAL
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import (
    FanMasterClient,
    FanMasterConnectionError,
    FanMasterError,
    FanMasterResponseError,
    MasterData,
    SlaveData,
    parse_master_status,
)
from .const import (
    CONF_MASTER_ID,
    CONF_SERIAL,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    MANUFACTURER,
    MODEL_MASTER,
    MODEL_SLAVE,
)

_LOGGER = logging.getLogger(__name__)

LOCATION_REFRESH_CYCLES = 10
MAX_CONSECUTIVE_SLAVE_TIMEOUTS = 2
# The master firmware always answers unit id 30 with an exception.
KNOWN_UNREACHABLE_SLAVE = 30

type FanMasterConfigEntry = ConfigEntry[FanMasterCoordinator]


@dataclass(frozen=True, slots=True)
class FanMasterData:
    """Result of one coordinator update."""

    master: MasterData
    slaves: dict[int, SlaveData | None] = field(default_factory=dict)


def slave_identifier(master_id: str, slave_id: int) -> str:
    """Return the device registry identifier of a slave."""
    return f"{master_id}_slave_{slave_id}"


def slave_name(data: MasterData, slave_id: int) -> str:
    """Return the device name of a slave."""
    return data.locations.get(slave_id) or f"Fan {slave_id}"


class FanMasterCoordinator(DataUpdateCoordinator[FanMasterData]):
    """Poll one Fan Master and all of its coded slaves."""

    config_entry: FanMasterConfigEntry

    def __init__(self, hass: HomeAssistant, entry: FanMasterConfigEntry) -> None:
        """Initialize the coordinator."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN} {entry.title}",
            update_interval=timedelta(
                seconds=entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
            ),
        )
        self.client = FanMasterClient(entry.data[CONF_HOST], entry.data[CONF_PORT])
        self.master_id: str = (
            entry.data.get(CONF_MASTER_ID) or entry.unique_id or entry.entry_id
        )
        self.serial: int | None = entry.data.get(CONF_SERIAL)
        self.known_slaves: set[int] = set()
        self._locations: dict[int, str] = {}
        self._locations_stale = True
        self._last_coding_mask: int | None = None
        self._cycle = 0
        self._failing_slaves: set[int] = set()
        self.diag_paused = False

    @property
    def master_device_info(self) -> DeviceInfo:
        """Return the device info of the master."""
        info = DeviceInfo(
            identifiers={(DOMAIN, self.master_id)},
            name=self.config_entry.title,
            manufacturer=MANUFACTURER,
            model=MODEL_MASTER,
        )
        if self.serial is not None:
            info["serial_number"] = str(self.serial)
        if self.data is not None:
            info["sw_version"] = self.data.master.appl_version
        return info

    def slave_device_info(self, slave_id: int) -> DeviceInfo:
        """Return the device info of a slave."""
        info = DeviceInfo(
            identifiers={(DOMAIN, slave_identifier(self.master_id, slave_id))},
            manufacturer=MANUFACTURER,
            model=MODEL_SLAVE,
            via_device=(DOMAIN, self.master_id),
        )
        if self.data is not None:
            info["name"] = slave_name(self.data.master, slave_id)
            if (slave := self.data.slaves.get(slave_id)) and slave.sw_version:
                info["sw_version"] = slave.sw_version
        else:
            info["name"] = f"Fan {slave_id}"
        return info

    async def _async_update_data(self) -> FanMasterData:
        """Read the master and every coded slave."""
        if self.diag_paused:
            raise UpdateFailed("diagnostic in progress")
        try:
            info = await self.client.async_read_master_info()
            status = await self.client.async_read_master_status()
        except FanMasterError as err:
            raise UpdateFailed(
                translation_domain=DOMAIN, translation_key="update_failed"
            ) from err

        coded = info.coded_slaves
        if (
            self._locations_stale
            or self._cycle % LOCATION_REFRESH_CYCLES == 0
            or info.coding_mask != self._last_coding_mask
        ):
            try:
                self._locations = await self.client.async_read_locations()
            except FanMasterError as err:
                _LOGGER.debug("Could not read slave locations: %s", err)
            else:
                self._locations_stale = False
        self._cycle += 1
        self._last_coding_mask = info.coding_mask

        slaves = await self._async_read_slaves(coded)
        self.known_slaves = set(coded)
        return FanMasterData(
            master=parse_master_status(info, status, self._locations),
            slaves=slaves,
        )

    async def _async_read_slaves(self, coded: list[int]) -> dict[int, SlaveData | None]:
        """Read all coded slaves; a failing slave never fails the update."""
        slaves: dict[int, SlaveData | None] = {}
        timeouts = 0
        for slave_id in coded:
            if timeouts >= MAX_CONSECUTIVE_SLAVE_TIMEOUTS:
                slaves[slave_id] = None
                continue
            try:
                slaves[slave_id] = await self.client.async_read_slave(slave_id)
            except FanMasterResponseError as err:
                slaves[slave_id] = None
                timeouts = 0
                self._log_slave_failure(slave_id, err)
            except FanMasterConnectionError as err:
                slaves[slave_id] = None
                timeouts += 1
                self._log_slave_failure(slave_id, err)
            else:
                timeouts = 0
                if slave_id in self._failing_slaves:
                    _LOGGER.info("Slave %s is reachable again", slave_id)
                    self._failing_slaves.discard(slave_id)
        self._failing_slaves.intersection_update(coded)
        return slaves

    def _log_slave_failure(self, slave_id: int, err: FanMasterError) -> None:
        if slave_id in self._failing_slaves:
            return
        self._failing_slaves.add(slave_id)
        level = (
            logging.DEBUG if slave_id == KNOWN_UNREACHABLE_SLAVE else logging.WARNING
        )
        _LOGGER.log(level, "Slave %s is coded but cannot be read: %s", slave_id, err)

    async def async_write_slave(self, slave_id: int, register: int, value: int) -> None:
        """Write a slave register and refresh the data."""
        try:
            await self.client.async_write_register(slave_id, register, value)
        except FanMasterError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="write_failed",
                translation_placeholders={"slave": str(slave_id)},
            ) from err
        await self.async_request_refresh()
