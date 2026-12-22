"""Tests for the Fan Master diagnostic client (bare pytest, no HA required)."""

from __future__ import annotations

import asyncio
import sys
from collections.abc import Awaitable, Callable
from datetime import datetime
from pathlib import Path

import pytest

sys.path.insert(
    0, str(Path(__file__).resolve().parent.parent / "custom_components" / "fan_master")
)

from diag import (
    DiagBusyError,
    DiagPortBusyError,
    DiagSession,
    FrameDecoder,
    UdsNegativeResponse,
    crc16_x25,
    encode_frame,
    read_ecu_info,
)
from diag.session import _LOCKS

APPL = bytes([0, 9, 0, 0x07, 0xE9, 3, 14, 10, 20, 30])


def test_crc_check_value() -> None:
    assert crc16_x25(b"123456789") == 0x906E


def test_frame_roundtrip_two_and_split() -> None:
    f1 = encode_frame(0, bytes([0x22, 0x00, 0x21]))
    f2 = encode_frame(3, bytes([0x7F, 0x22, 0x78]))
    assert f1[0] == 0x55 and f1[1] == 0x10 and f1[2] == 3
    dec = FrameDecoder()
    assert dec.feed(f1 + f2) == [(0, b"\x22\x00\x21"), (3, b"\x7f\x22\x78")]
    out = dec.feed(f1[:4])
    assert out == []
    assert dec.feed(f1[4:]) == [(0, b"\x22\x00\x21")]
    bad = bytearray(f1)
    bad[-1] ^= 1
    assert dec.feed(bytes(bad) + f2) == [(3, b"\x7f\x22\x78")]


async def _serve(handler: Callable[[int, bytes], list[tuple[int, bytes]]]):
    async def on_conn(r: asyncio.StreamReader, w: asyncio.StreamWriter) -> None:
        dec = FrameDecoder()
        try:
            while data := await r.read(1024):
                for sub, pdu in dec.feed(data):
                    for rsub, rpdu in handler(sub, pdu):
                        w.write(encode_frame(rsub, rpdu))
                        await w.drain()
                        if rpdu[:3] == b"\x7f\x22\x78":
                            await asyncio.sleep(0.05)
        except ConnectionError:
            pass
        w.close()

    server = await asyncio.start_server(on_conn, "127.0.0.1", 0)
    return server, server.sockets[0].getsockname()[1]


def _master(sub: int, pdu: bytes) -> list[tuple[int, bytes]]:
    if pdu == b"\x22\x00\x21":
        return (
            [(sub, b"\x62\x00\x21\x00\x0b")]
            if sub == 0
            else [
                (sub, b"\x7f\x22\x78"),
                (sub, b"\x7f\x22\x78"),
                (sub, b"\x62\x00\x21\x00\x09"),
            ]
        )
    if pdu == b"\x22\x00\x04":
        return [(sub, b"\x62\x00\x04" + APPL)]
    if pdu[0] == 0x22:
        return [(sub, b"\x7f\x22\x31")]
    return []


def run(coro_fn: Callable[[], Awaitable[None]]) -> None:
    _LOCKS.clear()
    asyncio.run(coro_fn())


def test_master_and_slave_requests() -> None:
    async def body() -> None:
        server, port = await _serve(_master)
        async with server, DiagSession("127.0.0.1", port) as s:
            assert await s.client(0).read_did(0x0021) == b"\x00\x0b"
            slave = s.client(3, p2=0.5, p2_star=1.0)
            assert await slave.read_did(0x0021) == b"\x00\x09"
            with pytest.raises(UdsNegativeResponse) as ei:
                await s.client(0).read_did(0x1234)
            assert ei.value.nrc == 0x31 and ei.value.nrc_name == "requestOutOfRange"

    run(body)


def test_read_ecu_info_appl_version() -> None:
    async def body() -> None:
        server, port = await _serve(_master)
        async with server, DiagSession("127.0.0.1", port) as s:
            info = await read_ecu_info(s.client(0))
            assert info.device_id == 11
            assert info.appl_version == "0.9.0"
            assert info.appl_build == datetime(2025, 3, 14, 10, 20, 30)
            assert info.hw_version is None and info.serial is None

    run(body)


def test_session_lock_busy() -> None:
    async def body() -> None:
        server, port = await _serve(_master)
        async with server:
            async with DiagSession("127.0.0.1", port):
                with pytest.raises(DiagBusyError):
                    async with DiagSession("127.0.0.1", port):
                        pass
            # released again afterwards
            async with DiagSession("127.0.0.1", port):
                pass

    run(body)


def test_port_busy_when_device_drops() -> None:
    async def body() -> None:
        async def drop(_r: asyncio.StreamReader, w: asyncio.StreamWriter) -> None:
            w.close()

        server = await asyncio.start_server(drop, "127.0.0.1", 0)
        port = server.sockets[0].getsockname()[1]
        async with server:
            with pytest.raises(DiagPortBusyError):
                async with DiagSession("127.0.0.1", port):
                    pass
            # lock must be released after failure
            with pytest.raises(DiagPortBusyError):
                async with DiagSession("127.0.0.1", port):
                    pass

    run(body)


def test_frame_length_above_1023_roundtrip():
    """Lengths use 4 bits in byte 1 (firmware: up to 1040 byte PDUs)."""
    pdu = bytes([0x63]) + bytes(range(256)) * 4  # 1025 bytes
    frame = encode_frame(5, pdu)
    assert frame[1] == 0x14 and frame[2] == 0x01
    assert FrameDecoder().feed(frame) == [(5, pdu)]


def test_serial_number_length_depends_on_device():
    """Master returns a u16 serial, fan controllers a u32 serial."""

    class Stub:
        def __init__(self, serial: bytes) -> None:
            self.serial = serial

        async def read_did(self, did: int) -> bytes:
            return {0x0007: self.serial, 0x0021: b"\x00\x09"}.get(did, b"\x00")

    master = asyncio.run(read_ecu_info(Stub(b"\x00\x01")))
    slave = asyncio.run(read_ecu_info(Stub(b"\x00\x01\x2c\x3a")))
    assert master.serial == 1
    assert slave.serial == 0x00012C3A


def test_firmware_list_is_filtered_per_ecu(tmp_path):
    """Master slot must never see fan controller firmware and vice versa."""
    from diag.fwstore import list_store

    for name in (
        "ecu11_appl0.9.0_fbl10.3.0_202612072219.hedz",
        "ecu9_appl0.74.0_fbl10.3.0_202612121629.hedz",
    ):
        (tmp_path / name).write_bytes(b"x")
    assert [f["ecu_id"] for f in list_store(tmp_path, 11)] == [11]
    assert [f["ecu_id"] for f in list_store(tmp_path, 9)] == [9]

