"""Tests for the parameter download sequence (bare pytest, no HA required)."""

from __future__ import annotations

import asyncio
import sys
from datetime import datetime
from pathlib import Path

import pytest

sys.path.insert(
    0, str(Path(__file__).resolve().parent.parent / "custom_components" / "fan_master")
)

from diag import UdsTimeout, flasher
from diag.flasher import FlashError, build_chunks, download_part


class FakeClient:
    """UdsClient stub recording requests and answering like the bootloader."""

    def __init__(self, block_len: int, app_state: int = 1, master: bool = False):
        self.block_len = block_len
        self.p2 = 1.0
        self.p2_star = 6.0
        self.requests: list[bytes] = []
        self.app_state = app_state
        self.erase_polls = 0

    def start_tester_present(self) -> None:
        pass

    async def stop_tester_present(self) -> None:
        pass

    async def diagnostic_session(self, session: int) -> None:
        self.requests.append(bytes([0x10, session]))

    async def request(self, pdu: bytes, *, expect_response: bool = True) -> bytes:
        self.requests.append(pdu)
        sid = pdu[0]
        if pdu[:3] == b"\x22\x00\x20":
            return bytes([0x62, 0x00, 0x20, self.app_state])
        if sid == 0x10:
            self.app_state = 1
            return bytes([0x50, pdu[1]])
        if sid == 0x34:
            return b"\x74\x20" + self.block_len.to_bytes(2, "big")
        if pdu[:2] == b"\x31\x03":
            self.erase_polls += 1
            if self.erase_polls == 1:
                raise UdsTimeout("quirk")
            return bytes([0x71, 0x03, 0x01, 0x90, 0x02, 0xFF, 0xFF, 100])
        if sid == 0x31:
            return bytes([0x71, pdu[1], 0x01, 0x90])
        if sid == 0x36:
            return bytes([0x76, pdu[1]])
        if sid == 0x37:
            return b"\x77"
        if sid == 0x2E:
            return b"\x6e\xf1\x01"
        if sid == 0x11:
            return b"\x51\x01"
        raise AssertionError(pdu.hex())


@pytest.fixture(autouse=True)
def _no_sleep(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fast(_: float) -> None:
        return None

    monkeypatch.setattr(flasher, "_sleep", fast)


def _run(client: FakeClient, data: bytes, **kw: object) -> list[tuple[float, str]]:
    events: list[tuple[float, str]] = []
    asyncio.run(
        download_part(
            client,  # type: ignore[arg-type]
            address=0x0803D800,
            data=data,
            progress=lambda p, m: events.append((p, m)),
            is_master=False,
            **kw,  # type: ignore[arg-type]
        )
    )
    return events


def test_build_chunks() -> None:
    assert [len(c) for c in build_chunks(bytes(2046), 1023)] == [1023, 1023, 0]
    assert [len(c) for c in build_chunks(bytes(180), 0x3FF)] == [180]
    assert [len(c) for c in build_chunks(bytes(2500), 1023)] == [1023, 1023, 454]


def test_single_chunk_sequence() -> None:
    data = bytes(range(180))
    client = FakeClient(0x3FF)
    events = _run(client, data)
    reqs = client.requests
    t = datetime.now()
    assert reqs[0] == b"\x22\x00\x20"
    assert reqs[1] == b"\x22\x00\x20"
    assert reqs[2][:3] == b"\x2e\xf1\x01"
    assert int.from_bytes(reqs[2][3:5], "big") in (t.year, t.year - 1, t.year + 1)
    assert len(reqs[2]) == 10
    assert reqs[3] == bytes.fromhex("34 00 34 08 03 d8 00 00 00 b4")
    assert reqs[4] == bytes.fromhex("31 01 01 90 05")
    assert reqs[5] == reqs[6] == bytes.fromhex("31 03 01 90")
    assert reqs[7] == bytes.fromhex("31 02 01 90")
    assert reqs[8] == b"\x36\x01" + data
    assert reqs[9] == b"\x37"
    assert reqs[10] == b"\x11\x01"
    assert len(reqs) == 11
    assert events[-1] == (100.0, "Done")


def test_exact_multiple_sends_empty_last_chunk() -> None:
    data = bytes(2046)
    client = FakeClient(1023)
    _run(client, data)
    transfers = [r for r in client.requests if r[0] == 0x36]
    assert [len(r) for r in transfers] == [2 + 1023, 2 + 1023, 2]
    assert transfers[2] == b"\x36\x03"


def test_stays_in_application() -> None:
    class Stuck(FakeClient):
        async def request(self, pdu: bytes, *, expect_response: bool = True) -> bytes:
            if pdu[0] == 0x10:
                self.requests.append(pdu)
                return bytes([0x50, pdu[1]])
            return await super().request(pdu)

    client = Stuck(1023, app_state=3)
    with pytest.raises(FlashError, match="stayed in application"):
        _run(client, bytes(10))
    assert client.requests[1:3] == [b"\x10\x03", b"\x10\x02"]
