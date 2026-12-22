"""Modbus TCP client and register parsing for the Fan Master."""

import asyncio
import logging
from collections.abc import Awaitable
from dataclasses import dataclass, field

from pymodbus.client import AsyncModbusTcpClient
from pymodbus.exceptions import ConnectionException, ModbusException
from pymodbus.pdu import ExceptionResponse, ModbusPDU

from .const import ACTIVE_MODES, FAN_COUNT, MAX_SLAVES, OPERATING_MODES

_LOGGER = logging.getLogger(__name__)

MASTER_UNIT_ID = 0

REQUEST_TIMEOUT = 3
REQUEST_RETRIES = 1

MASTER_INFO_REG_START = 0
MASTER_INFO_REG_COUNT = 12
MASTER_STATUS_REG_START = 320
MASTER_STATUS_REG_COUNT = 3
LOCATION_REG_START = 20
LOCATION_REGS_PER_SLAVE = 10
LOCATION_REG_CHUNK = 100
SLAVE_REG_COUNT = 50

_CODING_MASK = (1 << MAX_SLAVES) - 1
_DATASET_PLAUSIBLE_BIT = 31
_TEMP_INVALID = frozenset({0x7FFD, 0x7FFE, 0x7FFF})
_FAN_NOT_ATTACHED = 0xFFFE
_UNSET_U16 = 0xFFFF
_HUMIDITY_INVALID_MIN = 0xFFFD
_MAX_BOOST_LEVEL = 100


class FanMasterError(Exception):
    """Base error of the Fan Master client."""


class FanMasterConnectionError(FanMasterError):
    """The Fan Master could not be reached or did not answer."""


class FanMasterResponseError(FanMasterError):
    """The Fan Master answered with an exception or an unexpected response."""

    def __init__(
        self, unit: int, address: int, exception_code: int | None = None
    ) -> None:
        """Initialize the error."""
        super().__init__(
            f"Unit {unit} register {address}: exception code {exception_code}"
        )
        self.unit = unit
        self.address = address
        self.exception_code = exception_code


@dataclass(frozen=True, slots=True)
class MasterInfo:
    """Master registers 0..11."""

    fbl_version: str
    appl_version: str
    dtc: bool
    coding_mask: int
    dataset_plausible: bool

    @property
    def coded_slaves(self) -> list[int]:
        """Return the sorted ids (1..30) of all coded slaves."""
        return coded_slave_ids(self.coding_mask)


@dataclass(frozen=True, slots=True)
class MasterData:
    """All data read from the master."""

    fbl_version: str
    appl_version: str
    dtc: bool
    coding_mask: int
    dataset_plausible: bool
    worst_dewpoint: float | None
    lowest_supply_temp: float | None
    cooling_locked: bool
    locations: dict[int, str] = field(default_factory=dict)

    @property
    def coded_slaves(self) -> list[int]:
        """Return the sorted ids (1..30) of all coded slaves."""
        return coded_slave_ids(self.coding_mask)


@dataclass(frozen=True, slots=True)
class SlaveLink:
    """Radio link statistics of a slave (master firmware >= 0.10.0)."""

    seconds_since_stat: int | None
    stat_received: int
    ctrl_sent: int
    key_mismatch: int
    key_mismatch_max: int
    timeouts: int
    freq_offset_at_master_khz: float
    freq_offset_at_slave_khz: float


@dataclass(frozen=True, slots=True)
class SlaveData:
    """All data read from one slave."""

    sw_version: str | None
    dtc: bool
    comm_timeout: bool
    sleep: bool
    rssi_last: int
    rssi_filtered: int
    lqi: int
    operating_mode: int | None
    boost_level: int | None
    debug_mode: bool
    supply_temp: float | None
    supply_temp_raw: float | None
    return_temp: float | None
    room_temp: float | None
    humidity: float | None
    dewpoint: float | None
    fan_rpm: tuple[int | None, ...]
    fan_attached: tuple[bool, ...]
    fan_speed: int | None
    active_mode: int | None
    window_open: bool
    link: SlaveLink | None = None


def coded_slave_ids(coding_mask: int) -> list[int]:
    """Return the sorted slave ids (1..30) set in a coding mask."""
    return [i + 1 for i in range(MAX_SLAVES) if coding_mask >> i & 1]


def _int16(raw: int) -> int:
    """Interpret a 16 bit register as signed."""
    return raw - 0x10000 if raw >= 0x8000 else raw


def _temperature(raw: int) -> float | None:
    """Convert a temperature register (int16, 0.1 degC) to degC."""
    if raw in _TEMP_INVALID:
        return None
    return _int16(raw) / 10


def _version(major: int, minor: int, patch: int) -> str:
    return f"{major}.{minor}.{patch}"


def parse_master_info(regs: list[int]) -> MasterInfo:
    """Parse master registers 0..11."""
    raw = b"".join(reg.to_bytes(2, "big") for reg in regs[:3])
    coding = regs[10] << 16 | regs[11]
    return MasterInfo(
        fbl_version=_version(raw[0], raw[1], raw[2]),
        appl_version=_version(raw[3], raw[4], raw[5]),
        dtc=bool(regs[3] & 0xFF),
        coding_mask=coding & _CODING_MASK,
        dataset_plausible=bool(coding >> _DATASET_PLAUSIBLE_BIT & 1),
    )


def parse_master_status(
    info: MasterInfo, regs: list[int], locations: dict[int, str]
) -> MasterData:
    """Combine master info with registers 320..322."""
    return MasterData(
        fbl_version=info.fbl_version,
        appl_version=info.appl_version,
        dtc=info.dtc,
        coding_mask=info.coding_mask,
        dataset_plausible=info.dataset_plausible,
        worst_dewpoint=_temperature(regs[0]),
        lowest_supply_temp=_temperature(regs[1]),
        cooling_locked=bool(regs[2] & 0xFF),
        locations=locations,
    )


def parse_locations(regs: list[int]) -> dict[int, str]:
    """Parse the 300 location registers (20..319) into slave id -> name."""
    locations: dict[int, str] = {}
    for slave_id in range(1, MAX_SLAVES + 1):
        start = (slave_id - 1) * LOCATION_REGS_PER_SLAVE
        raw = b"".join(
            reg.to_bytes(2, "big")
            for reg in regs[start : start + LOCATION_REGS_PER_SLAVE]
        )
        raw = raw.split(b"\x00", 1)[0]
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            text = raw.decode("latin-1", errors="ignore")
        locations[slave_id] = "".join(ch for ch in text if ch.isprintable()).strip()
    return locations


def parse_slave(regs: list[int]) -> SlaveData:
    """Parse the 50 slave registers."""
    sw_bytes = (regs[0] >> 8, regs[0] & 0xFF, regs[1] >> 8)
    sw_version = None if sw_bytes == (0xFF, 0xFF, 0xFF) else _version(*sw_bytes)

    humidity_raw = regs[34]
    humidity = None if humidity_raw >= _HUMIDITY_INVALID_MIN else humidity_raw / 10

    fan_rpm: list[int | None] = []
    fan_attached: list[bool] = []
    for raw in regs[36 : 36 + FAN_COUNT]:
        fan_attached.append(raw != _FAN_NOT_ATTACHED)
        fan_rpm.append(None if raw >= _FAN_NOT_ATTACHED else raw)

    operating_mode = regs[20]
    boost_level = regs[21]
    active_mode = regs[48]
    fan_speed = regs[47]

    return SlaveData(
        sw_version=sw_version,
        dtc=bool(regs[2]),
        comm_timeout=bool(regs[3]),
        sleep=bool(regs[4]),
        rssi_last=_int16(regs[5]),
        rssi_filtered=_int16(regs[6]),
        lqi=regs[7] & 0xFF,
        operating_mode=operating_mode
        if operating_mode < len(OPERATING_MODES)
        else None,
        boost_level=boost_level if boost_level <= _MAX_BOOST_LEVEL else None,
        debug_mode=bool(regs[22]),
        supply_temp=_temperature(regs[30]),
        supply_temp_raw=_temperature(regs[31]),
        return_temp=_temperature(regs[32]),
        room_temp=_temperature(regs[33]),
        humidity=humidity,
        dewpoint=_temperature(regs[35]),
        fan_rpm=tuple(fan_rpm),
        fan_attached=tuple(fan_attached),
        fan_speed=None if fan_speed == _UNSET_U16 else fan_speed,
        active_mode=active_mode if active_mode < len(ACTIVE_MODES) else None,
        window_open=bool(regs[49]),
        link=parse_slave_link(regs, sw_version is not None),
    )


def parse_slave_link(regs: list[int], online: bool) -> SlaveLink | None:
    """Parse the link statistics in registers 8..17 (all zero on old master SW)."""
    if not any(regs[8:18]):
        return None
    seconds = regs[8]
    return SlaveLink(
        seconds_since_stat=None if seconds == _UNSET_U16 else seconds,
        stat_received=(regs[9] << 16) | regs[10],
        ctrl_sent=(regs[11] << 16) | regs[12],
        key_mismatch=regs[13] & 0xFF,
        key_mismatch_max=regs[14],
        timeouts=regs[15],
        freq_offset_at_master_khz=_int16(regs[16]) / 10,
        freq_offset_at_slave_khz=_int16(regs[17]) / 10,
    )


class FanMasterClient:
    """Serialized async Modbus TCP access to one Fan Master."""

    def __init__(self, host: str, port: int) -> None:
        """Initialize the client."""
        self.host = host
        self.port = port
        self._lock = asyncio.Lock()
        self._client = AsyncModbusTcpClient(
            host,
            port=port,
            timeout=REQUEST_TIMEOUT,
            retries=REQUEST_RETRIES,
            reconnect_delay=0,
        )

    async def _async_ensure_connected(self) -> None:
        if self._client.connected:
            return
        try:
            connected = await self._client.connect()
        except (ModbusException, OSError, TimeoutError) as err:
            raise FanMasterConnectionError(
                f"Cannot connect to {self.host}:{self.port}"
            ) from err
        if not connected:
            raise FanMasterConnectionError(f"Cannot connect to {self.host}:{self.port}")

    async def async_read_registers(
        self, unit: int, address: int, count: int
    ) -> list[int]:
        """Read holding registers of a unit."""
        async with self._lock:
            await self._async_ensure_connected()
            response = await self._async_execute(
                unit,
                address,
                self._client.read_holding_registers(
                    address, count=count, device_id=unit
                ),
            )
        registers: list[int] = response.registers
        if len(registers) != count:
            raise FanMasterResponseError(unit, address)
        return registers

    async def async_write_register(self, unit: int, address: int, value: int) -> None:
        """Write a single holding register (FC 0x06) of a slave."""
        async with self._lock:
            await self._async_ensure_connected()
            await self._async_execute(
                unit,
                address,
                self._client.write_register(address, value, device_id=unit),
            )

    async def _async_execute(
        self, unit: int, address: int, request: Awaitable[ModbusPDU]
    ) -> ModbusPDU:
        try:
            response = await request
        except ConnectionException as err:
            self._client.close()
            raise FanMasterConnectionError(
                f"Connection lost while talking to unit {unit}"
            ) from err
        except (ModbusException, OSError, TimeoutError) as err:
            raise FanMasterConnectionError(
                f"No response from unit {unit} register {address}"
            ) from err
        if response.isError():
            if isinstance(response, ExceptionResponse):
                raise FanMasterResponseError(unit, address, response.exception_code)
            raise FanMasterConnectionError(
                f"Invalid response from unit {unit} register {address}"
            )
        return response

    async def async_read_master_info(self) -> MasterInfo:
        """Read and parse master registers 0..11."""
        regs = await self.async_read_registers(
            MASTER_UNIT_ID, MASTER_INFO_REG_START, MASTER_INFO_REG_COUNT
        )
        return parse_master_info(regs)

    async def async_read_master_status(self) -> list[int]:
        """Read master registers 320..322."""
        return await self.async_read_registers(
            MASTER_UNIT_ID, MASTER_STATUS_REG_START, MASTER_STATUS_REG_COUNT
        )

    async def async_read_locations(self) -> dict[int, str]:
        """Read the location names of all 30 slaves."""
        regs: list[int] = []
        total = MAX_SLAVES * LOCATION_REGS_PER_SLAVE
        for offset in range(0, total, LOCATION_REG_CHUNK):
            regs += await self.async_read_registers(
                MASTER_UNIT_ID,
                LOCATION_REG_START + offset,
                min(LOCATION_REG_CHUNK, total - offset),
            )
        return parse_locations(regs)

    async def async_read_slave(self, slave_id: int) -> SlaveData:
        """Read and parse all registers of a slave."""
        regs = await self.async_read_registers(slave_id, 0, SLAVE_REG_COUNT)
        return parse_slave(regs)

    def close(self) -> None:
        """Close the connection."""
        self._client.close()


async def async_probe(host: str, port: int) -> MasterInfo:
    """Connect to a Fan Master and read its basic information."""
    client = FanMasterClient(host, port)
    try:
        return await client.async_read_master_info()
    finally:
        client.close()
