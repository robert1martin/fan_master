"""Parameter download (UDS flashing sequence of the vendor tool). Pure asyncio."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from datetime import datetime
from typing import Literal

from .transport import DiagError
from .uds import UdsClient, UdsNegativeResponse, UdsTimeout

_LOGGER = logging.getLogger(__name__)

DID_APP_STATE = 0x0020
APP_STATE_FBL = 1
APP_STATE_APPL = 3
ROUTINE_ERASE = bytes([0x01, 0x90])
ROUTINE_VERIFY = bytes([0x01, 0x95])
ADDR_FBL = 0x08000000
ADDR_APPL = 0x08010000
TRAILER_HEAD = bytes([0xBA, 0xBE, 0xF4, 0x12])
TRAILER_TAIL = bytes([0x45, 0x41, 0x0B, 0xED])
VERIFY_MAX_TICKS = 5
FBL_PATCH_SLEEP = 5.0
FBL_PATCH_WAIT_TICKS = 30
SLAVE_P2 = 2.0
FBL_P2_STAR = 10.0
NRC_INCORRECT_LENGTH = 0x13
ERASE_MAX_STALL_TICKS = 10
RECONNECT_ATTEMPTS = 10

Progress = Callable[[float, str], None]
Finalize = Literal["reset", "fbl_patch", "none"]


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


def secureboot_trailer(checksum: int) -> bytes:
    """12-byte SecureBoot trailer appended to FBL/APPL images."""
    return TRAILER_HEAD + checksum.to_bytes(4, "big") + TRAILER_TAIL


TRANSFER_RETRIES = 3


async def _transfer_block(client: UdsClient, bsc: int, chunk: bytes) -> bytes:
    """Send one TransferData block; repeat it (same counter) after a timeout.

    The master already repeats every radio frame; this covers a request that was
    lost completely. If the bootloader did receive the block and only the answer
    got lost, it rejects the repetition (NRC 0x73) and the transfer must be
    restarted - nothing worse than without the retry.
    """
    for attempt in range(TRANSFER_RETRIES + 1):
        try:
            return await client.request(bytes([0x36, bsc]) + chunk)
        except UdsTimeout:
            if attempt == TRANSFER_RETRIES:
                raise
            _LOGGER.warning(
                "TransferData block %d timed out, retry %d/%d",
                bsc,
                attempt + 1,
                TRANSFER_RETRIES,
            )
    raise AssertionError("unreachable")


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


async def _verify(client: UdsClient, address: int, progress: Progress) -> None:
    """Run the image verification routine (0x0195) and finalise the flash."""
    progress(0.0, "verify")
    await client.request(
        bytes([0x31, 0x01])
        + ROUTINE_VERIFY
        + bytes([0x05])
        + address.to_bytes(4, "big")
    )
    ticks = 0
    while True:
        await _sleep(1.0)
        try:
            resp = await client.request(bytes([0x31, 0x03]) + ROUTINE_VERIFY)
        except UdsTimeout:
            resp = b""
        if len(resp) >= 7:
            status = resp[4]
            result = int.from_bytes(resp[5:7], "big")
            if status == 0x02 and result == 0xFFFF:
                break
            if result == 0x0000:
                raise FlashError(f"verification failed: {resp.hex(' ')}")
        ticks += 1
        if ticks > VERIFY_MAX_TICKS:
            raise FlashError("verification timed out")
    progress(100.0, "verify")


async def _wait_fbl_patch(
    client: UdsClient,
    is_master: bool,
    reconnect: Callable[[], Awaitable[UdsClient]] | None,
) -> UdsClient:
    """Wait for the FBL patcher to finish and the new bootloader to answer."""
    await _sleep(FBL_PATCH_SLEEP)
    active = client
    last: Exception | None = None
    need_reconnect = is_master
    for _ in range(FBL_PATCH_WAIT_TICKS):
        try:
            if need_reconnect:
                if reconnect is None:
                    raise FlashError("master requires a reconnect callback")
                active = await reconnect()
                need_reconnect = False
            state = await read_app_state(active)
        except FlashError:
            raise
        except DiagError as err:  # includes UdsTimeout / connection loss
            last = err
            if is_master and not isinstance(err, UdsTimeout):
                need_reconnect = True
            await _sleep(1.0)
            continue
        if state != APP_STATE_FBL:
            raise FlashError(f"unexpected app state {state} after bootloader update")
        return active
    raise FlashError(f"ECU did not return after bootloader update: {last}")


async def download_part(
    client: UdsClient,
    *,
    address: int,
    data: bytes,
    progress: Progress,
    is_master: bool,
    reconnect: Callable[[], Awaitable[UdsClient]] | None = None,
    verify_address: int | None = None,
    finalize: Finalize = "reset",
    progress_range: tuple[float, float] = (0.0, 100.0),
    stage: str | None = None,
    compressed: bytes | None = None,
) -> UdsClient:
    """Download ``data`` to flash ``address``.

    ``compressed`` = ``lzss.compress(data)`` (computed by the caller in an
    executor): RequestDownload is tried with dataFormat 0x10 (size = uncompressed
    length) and the compressed stream is transferred; if the ECU answers with a
    negative response the download falls back to uncompressed (0x00).

    The caller owns the connection. For the master the connection drops when it
    reboots into the bootloader and ``reconnect`` must return a fresh client.
    Works when the ECU already is in the bootloader (state 1).
    ``verify_address`` runs routine 0x0195 after TransferExit (FBL/APPL).
    ``finalize``: "reset" = ECU reset; "fbl_patch" = no reset, wait for the
    bootloader updater and return the client once the FBL answers again;
    "none" = leave the ECU in the bootloader. Returns the active client.
    """
    lo, hi = progress_range

    def report(pct: float, legacy: str, key: str | None = None) -> None:
        msg = f"{stage}_{key}" if stage and key else legacy
        progress(lo + (hi - lo) * pct / 100.0, msg)

    def erase_progress(pct: float, _msg: str) -> None:
        report(pct, "Erase", "erase")

    if not is_master:
        client.p2 = max(client.p2, SLAVE_P2)
    client.p2_star = max(client.p2_star, FBL_P2_STAR if not is_master else 6.0)
    active = client
    try:
        report(0.0, "Bootloader", "bootloader")
        active = await _enter_bootloader(client, is_master, reconnect)
        if active is not client and not is_master:  # pragma: no cover
            raise FlashError("unexpected client change")
        if is_master:
            active.p2_star = max(active.p2_star, 6.0)
        await _wait_for_fbl(active)
        active.start_tester_present()
        await _write_system_time(active)

        request_tail = address.to_bytes(4, "big") + len(data).to_bytes(3, "big")
        stream = data
        resp = b""
        if compressed is not None:
            try:
                resp = await active.request(bytes([0x34, 0x10, 0x34]) + request_tail)
                stream = compressed
            except UdsNegativeResponse as err:
                _LOGGER.info(
                    "RequestDownload with LZSS rejected (%s), retrying uncompressed",
                    err,
                )
        if stream is data:
            resp = await active.request(bytes([0x34, 0x00, 0x34]) + request_tail)
        length_format = resp[1] >> 4 if len(resp) > 1 else 0
        if length_format == 0 or len(resp) < 2 + length_format:
            raise FlashError(f"bad RequestDownload response: {resp.hex(' ')}")
        block_len = int.from_bytes(resp[2 : 2 + length_format], "big")

        await _erase(active, erase_progress)

        chunks = build_chunks(stream, block_len)
        bsc = 1
        sent = 0
        for chunk in chunks:
            resp = await _transfer_block(active, bsc, chunk)
            if len(resp) < 2 or resp[1] != bsc:
                raise FlashError(f"bad TransferData response: {resp.hex(' ')}")
            sent += len(chunk)
            report(30.0 + 60.0 * sent / max(len(stream), 1), "Transfer", "transfer")
            bsc = (bsc + 1) & 0xFF

        await active.request(b"7")
        if verify_address is not None:
            await _verify(
                active,
                verify_address,
                lambda p, _m: report(90.0 + p / 20.0, "Verify", "verify"),
            )
            try:
                await active.request(bytes([0x31, 0x02]) + ROUTINE_VERIFY)
            except DiagError as err:
                if finalize != "fbl_patch":
                    raise
                _LOGGER.debug("Verify stop dropped (FBL patcher started): %s", err)

        if finalize == "fbl_patch":
            await active.stop_tester_present()
            report(95.0, "FBL patch", "patch")
            active = await _wait_fbl_patch(active, is_master, reconnect)
        elif finalize == "reset":
            await _sleep(2.0)
            await active.stop_tester_present()
            report(97.0, "Reset", "reset")
            try:
                await active.request(bytes([0x11, 0x01]))
            except DiagError as err:
                _LOGGER.debug("ECU reset connection error (tolerated): %s", err)
            await _sleep(1.0)
        report(100.0, "Done", "done")
        return active
    finally:
        await active.stop_tester_present()
        if active is not client:
            await client.stop_tester_present()
