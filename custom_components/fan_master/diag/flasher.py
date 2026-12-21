"""Parameter download (UDS flashing sequence of the vendor tool). Pure asyncio."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from datetime import datetime

from .transport import DiagError
from .uds import UdsClient, UdsNegativeResponse, UdsTimeout

_LOGGER = logging.getLogger(__name__)

DID_APP_STATE = 0x0020
APP_STATE_FBL = 1
APP_STATE_APPL = 3
ROUTINE_ERASE = bytes([0x01, 0x90])
SLAVE_P2 = 2.0
FBL_P2_STAR = 10.0
NRC_INCORRECT_LENGTH = 0x13
ERASE_MAX_STALL_TICKS = 10
RECONNECT_ATTEMPTS = 10

Progress = Callable[[float, str], None]


class FlashError(DiagError):
    """Flashing / parameter download failed."""


async def _sleep(seconds: float) -> None:
    await asyncio.sleep(seconds)


async def read_app_state(client: UdsClient) -> int:
    """Read DID 0x0020 (1 = FBL, 3 = APPL)."""
    resp = await client.request(bytes([0x22, 0x00, 0x20]))
    if len(resp) < 4:
        raise FlashError(f"short app state response: {resp.hex(' ')}")
    return resp[3]


def build_chunks(data: bytes, block_len: int) -> list[bytes]:
    """Replicate the vendor tool: a final (possibly empty) short chunk is sent."""
    if block_len <= 0:
        raise FlashError(f"invalid block length {block_len}")
    full = len(data) // block_len
    chunks = [data[i * block_len : (i + 1) * block_len] for i in range(full)]
    chunks.append(data[full * block_len :])
    return chunks


async def _enter_bootloader(
    client: UdsClient,
    is_master: bool,
    reconnect: Callable[[], Awaitable[UdsClient]] | None,
) -> UdsClient:
    state = await read_app_state(client)
    if state != APP_STATE_APPL:
        return client
    await client.diagnostic_session(0x03)
    client.start_tester_present()
    try:
        await client.request(bytes([0x10, 0x02]))
    except DiagError as err:
        if not is_master:
            raise
        _LOGGER.debug("Master dropped connection on programming session: %s", err)
    await client.stop_tester_present()
    if is_master:
        if reconnect is None:
            raise FlashError("master requires a reconnect callback")
        last: Exception | None = None
        for attempt in range(RECONNECT_ATTEMPTS):
            try:
                return await reconnect()
            except DiagError as err:
                last = err
                _LOGGER.debug("Reconnect %d failed: %s", attempt + 1, err)
                await _sleep(1.0)
        raise FlashError(f"reconnect to master failed: {last}")
    await _sleep(0.5)
    return client


async def _wait_for_fbl(client: UdsClient) -> None:
    for attempt in range(3):
        try:
            state = await read_app_state(client)
        except UdsTimeout:
            if attempt == 2:
                raise
            await _sleep(0.5)
            continue
        if state == APP_STATE_FBL:
            return
        if state == APP_STATE_APPL:
            raise FlashError("ECU stayed in application")
        await _sleep(0.5)
    raise FlashError("ECU did not enter bootloader")


async def _write_system_time(client: UdsClient) -> None:
    now = datetime.now()  # noqa: DTZ005 - local time like the vendor tool
    pdu = (
        bytes([0x2E, 0xF1, 0x01])
        + now.year.to_bytes(2, "big")
        + bytes([now.month, now.day, now.hour, now.minute, now.second])
    )
    try:
        await client.request(pdu)
    except DiagError as err:
        _LOGGER.warning("Writing system time failed (ignored): %s", err)


async def _erase(client: UdsClient, progress: Progress) -> None:
    start = bytes([0x31, 0x01]) + ROUTINE_ERASE + bytes([0x05])
    try:
        await client.request(start)
    except DiagError as err:
        _LOGGER.debug("Erase start failed, retrying once: %s", err)
        await _sleep(0.5)
        await client.request(start)
    last_percent = -1
    stalled = 0
    while True:
        await _sleep(1.0)
        try:
            resp = await client.request(bytes([0x31, 0x03]) + ROUTINE_ERASE)
        except UdsTimeout:
            stalled += 1
        except UdsNegativeResponse as err:
            if err.nrc != NRC_INCORRECT_LENGTH:
                raise
            stalled += 1
        else:
            if len(resp) < 8:
                raise FlashError(f"short erase status: {resp.hex(' ')}")
            status = resp[4]
            result = int.from_bytes(resp[5:7], "big")
            percent = resp[7]
            if status == 0x02 and result == 0xFFFF:
                break
            if result == 0x0000:
                raise FlashError(f"erase failed: {resp.hex(' ')}")
            if percent != last_percent:
                last_percent = percent
                stalled = 0
                progress(0.3 * percent, "Erase")
            else:
                stalled += 1
        if stalled >= ERASE_MAX_STALL_TICKS:
            raise FlashError("erase timed out")
    progress(30.0, "Erase")
    await _sleep(0.1)
    try:
        await client.request(bytes([0x31, 0x02]) + ROUTINE_ERASE)
    except DiagError as err:
        _LOGGER.debug("Erase stop failed (ignored): %s", err)


async def download_part(
    client: UdsClient,
    *,
    address: int,
    data: bytes,
    progress: Progress,
    is_master: bool,
    reconnect: Callable[[], Awaitable[UdsClient]] | None = None,
    verify_address: int | None = None,
) -> None:
    """Download ``data`` to flash ``address`` (parameter page, uncompressed).

    The caller owns the connection. For the master the connection drops when it
    reboots into the bootloader and ``reconnect`` must return a fresh client.
    ``verify_address`` is reserved for the application verification routine.
    """
    if not is_master:
        client.p2 = max(client.p2, SLAVE_P2)
    client.p2_star = max(client.p2_star, FBL_P2_STAR if not is_master else 6.0)
    active = client
    try:
        progress(0.0, "Bootloader")
        active = await _enter_bootloader(client, is_master, reconnect)
        if active is not client and not is_master:  # pragma: no cover
            raise FlashError("unexpected client change")
        if is_master:
            active.p2_star = max(active.p2_star, 6.0)
        await _wait_for_fbl(active)
        active.start_tester_present()
        await _write_system_time(active)

        resp = await active.request(
            bytes([0x34, 0x00, 0x34])
            + address.to_bytes(4, "big")
            + len(data).to_bytes(3, "big")
        )
        length_format = resp[1] >> 4 if len(resp) > 1 else 0
        if length_format == 0 or len(resp) < 2 + length_format:
            raise FlashError(f"bad RequestDownload response: {resp.hex(' ')}")
        block_len = int.from_bytes(resp[2 : 2 + length_format], "big")

        await _erase(active, progress)

        chunks = build_chunks(data, block_len)
        bsc = 1
        sent = 0
        for chunk in chunks:
            resp = await active.request(bytes([0x36, bsc]) + chunk)
            if len(resp) < 2 or resp[1] != bsc:
                raise FlashError(f"bad TransferData response: {resp.hex(' ')}")
            sent += len(chunk)
            progress(30.0 + 60.0 * sent / max(len(data), 1), "Transfer")
            bsc = (bsc + 1) & 0xFF

        await active.request(b"\x37")
        # TODO: APPL verification routine via ``verify_address`` (not needed for params)

        await _sleep(2.0)
        await active.stop_tester_present()
        try:
            await active.request(bytes([0x11, 0x01]))
        except DiagError as err:
            _LOGGER.debug("ECU reset connection error (tolerated): %s", err)
        await _sleep(1.0)
        progress(100.0, "Done")
    finally:
        await active.stop_tester_present()
        if active is not client:
            await client.stop_tester_present()
