"""Minimal UDS client on top of :class:`DiagTransport`."""

from __future__ import annotations

import asyncio
import contextlib
import logging
from dataclasses import dataclass
from datetime import datetime

from .transport import DiagError, DiagTransport

_LOGGER = logging.getLogger(__name__)

NRC_NAMES: dict[int, str] = {
    0x10: "generalReject",
    0x11: "serviceNotSupported",
    0x12: "subFunctionNotSupported",
    0x13: "incorrectMessageLength",
    0x22: "conditionsNotCorrect",
    0x24: "requestSequenceError",
    0x31: "requestOutOfRange",
    0x33: "securityAccessDenied",
    0x72: "generalProgrammingFailure",
    0x78: "responsePending",
    0x7E: "subFunctionNotSupportedInActiveSession",
    0x7F: "serviceNotSupportedInActiveSession",
}

DEFAULT_P2 = 1.0
DEFAULT_P2_STAR = 6.0
SLAVE_P2 = 2.0
TESTER_PRESENT_INTERVAL = 2.0


class UdsError(DiagError):
    """Base UDS error."""


class UdsTimeout(UdsError):
    """No (complete) response within P2 / P2*."""


class UdsNegativeResponse(UdsError):
    def __init__(self, sid: int, nrc: int) -> None:
        self.sid = sid
        self.nrc = nrc
        self.nrc_name = NRC_NAMES.get(nrc, "unknown")
        super().__init__(
            f"negative response to 0x{sid:02X}: 0x{nrc:02X} ({self.nrc_name})"
        )


class UdsClient:
    """UDS requests towards one subsystem (0 = master, 1..30 = slave)."""

    def __init__(
        self,
        transport: DiagTransport,
        subsystem_id: int = 0,
        p2: float | None = None,
        p2_star: float = DEFAULT_P2_STAR,
    ) -> None:
        self.transport = transport
        self.subsystem_id = subsystem_id
        self.p2 = (
            p2 if p2 is not None else (DEFAULT_P2 if subsystem_id == 0 else SLAVE_P2)
        )
        self.p2_star = p2_star
        self._lock = asyncio.Lock()
        self._tp_task: asyncio.Task[None] | None = None

    async def request(self, pdu: bytes, *, expect_response: bool = True) -> bytes:
        async with self._lock:
            await self.transport.send(self.subsystem_id, pdu)
            if not expect_response:
                return b""
            sid = pdu[0]
            timeout = self.p2
            while True:
                try:
                    resp = await self.transport.receive(self.subsystem_id, timeout)
                except TimeoutError as err:
                    raise UdsTimeout(f"no response to {pdu.hex(' ')}") from err
                if not resp:
                    continue
                if resp[0] == 0x7F and len(resp) >= 3:
                    if resp[1] != sid:
                        continue
                    if resp[2] == 0x78:
                        timeout = self.p2_star
                        continue
                    raise UdsNegativeResponse(sid, resp[2])
                if resp[0] == sid + 0x40:
                    return resp
                _LOGGER.debug("Unexpected response %s", resp.hex(" "))

    async def read_did(self, did: int) -> bytes:
        resp = await self.request(bytes([0x22, did >> 8, did & 0xFF]))
        if len(resp) < 3 or int.from_bytes(resp[1:3], "big") != did:
            raise UdsError(f"DID echo mismatch for 0x{did:04X}: {resp.hex(' ')}")
        return resp[3:]

    async def diagnostic_session(self, session: int) -> None:
        await self.request(bytes([0x10, session]))

    async def ecu_reset(self, kind: int = 1) -> None:
        await self.request(bytes([0x11, kind]))

    async def read_dtcs(self, mask: int = 0xFF) -> list[tuple[int, int]]:
        resp = await self.request(bytes([0x19, 0x02, mask]))
        data = resp[3:]  # 59 02 availabilityMask
        return [
            (int.from_bytes(data[i : i + 3], "big"), data[i + 3])
            for i in range(0, len(data) - 3, 4)
        ]

    def start_tester_present(self, interval: float = TESTER_PRESENT_INTERVAL) -> None:
        if self._tp_task and not self._tp_task.done():
            return
        self._tp_task = asyncio.create_task(self._tester_present_loop(interval))

    async def stop_tester_present(self) -> None:
        if self._tp_task:
            self._tp_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._tp_task
            self._tp_task = None

    async def _tester_present_loop(self, interval: float) -> None:
        while True:
            await asyncio.sleep(interval)
            try:
                await self.request(b"\x3e\x80", expect_response=False)
            except DiagError as err:
                _LOGGER.debug("Tester present failed: %s", err)
                return


@dataclass
class EcuInfo:
    device_id: int | None = None
    app_state: int | None = None
    fbl_version: str | None = None
    appl_version: str | None = None
    appl_build: datetime | None = None
    hw_version: str | None = None
    serial: int | None = None

    @property
    def app_state_name(self) -> str | None:
        return (
            {1: "FBL", 3: "APPL"}.get(self.app_state, None)
            if self.app_state is not None
            else None
        )


async def _opt(client: UdsClient, did: int) -> bytes | None:
    try:
        return await client.read_did(did)
    except UdsNegativeResponse as err:
        _LOGGER.debug("DID 0x%04X: %s", did, err)
        return None


async def read_ecu_info(client: UdsClient) -> EcuInfo:
    info = EcuInfo()
    if (d := await _opt(client, 0x0021)) and len(d) >= 2:
        info.device_id = int.from_bytes(d[:2], "big")
    if d := await _opt(client, 0x0020):
        info.app_state = d[0]
    if (d := await _opt(client, 0x0002)) and len(d) >= 3:
        info.fbl_version = f"{d[0]}.{d[1]}.{d[2]}"
    if (d := await _opt(client, 0x0004)) and len(d) >= 10:
        info.appl_version = f"{d[0]}.{d[1]}.{d[2]}"
        with contextlib.suppress(ValueError):
            info.appl_build = datetime(
                int.from_bytes(d[3:5], "big"), d[5], d[6], d[7], d[8], d[9]
            )
    if d := await _opt(client, 0x0001):
        info.hw_version = d.decode("ascii", errors="replace").strip("\x00 ")
    # Serial number: u16 on the master, u32 on the fan controllers (OTP layout
    # differs per project) - use the full length the device returns.
    if (d := await _opt(client, 0x0007)) and len(d) >= 2:
        info.serial = int.from_bytes(d[:4], "big")
    return info
