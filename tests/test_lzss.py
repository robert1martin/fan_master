"""LZSS (port of the vendor tool's LZSS.cs) and compressed downloads."""

from __future__ import annotations

import asyncio
import os
import random
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(
    0, str(Path(__file__).resolve().parent.parent / "custom_components" / "fan_master")
)

from diag import UdsNegativeResponse, flasher, lzss
from diag.flasher import build_chunks, download_part, secureboot_trailer
from diag.heded import load_firmware
from test_flasher import FakeClient

REAL_IMAGE = Path(
    r"D:\HA Workspace\Proj_RoomFANHeatCooler_SW_Master\Workspace\RFHC_Master_APPL"
    r"\RFHC_Master_APPL\Build_Out\ECUData\RFHC_Master_ECU.heded"
)


@pytest.fixture(autouse=True)
def _no_sleep(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fast(_: float) -> None:
        return None

    monkeypatch.setattr(flasher, "_sleep", fast)


def _structured(n: int) -> bytes:
    rnd = random.Random(7)
    words = [
        bytes(rnd.randrange(256) for _ in range(rnd.randrange(2, 12)))
        for _ in range(40)
    ]
    out = bytearray()
    while len(out) < n:
        out += rnd.choice(words)
    return bytes(out[:n])


@pytest.mark.parametrize("n", [0, 1, 2, 3, 17, 18, 19, 20, 100])
def test_roundtrip_small(n: int) -> None:
    data = bytes(random.Random(n).randrange(256) for _ in range(n))
    assert lzss.decompress(lzss.compress(data)) == data


def test_roundtrip_zeros_and_structured() -> None:
    zeros = bytes(5000)
    comp = lzss.compress(zeros)
    assert len(comp) < 700
    assert lzss.decompress(comp) == zeros
    data = _structured(30000)
    comp = lzss.compress(data)
    assert len(comp) < len(data)
    assert lzss.decompress(comp) == data


def test_roundtrip_random_70k() -> None:
    data = random.Random(1).randbytes(70 * 1024)
    assert lzss.decompress(lzss.compress(data)) == data


def test_known_vector() -> None:
    # Literals only: flag byte with one bit per literal.
    assert lzss.compress(b"A") == bytes([0x01, 0x41])
    assert lzss.compress(b"AB") == bytes([0x03, 0x41, 0x42])
    assert lzss.decompress(bytes([0x03, 0x41, 0x42])) == b"AB"


@pytest.fixture(scope="module")
def real_image() -> bytes:
    if not REAL_IMAGE.is_file():
        pytest.skip("real master image not available")
    fw = load_firmware(REAL_IMAGE)
    assert fw.appl is not None
    return fw.appl.data + secureboot_trailer(fw.appl.checksum)


def test_real_image_roundtrip(real_image: bytes) -> None:
    t0 = time.perf_counter()
    comp = lzss.compress(real_image)
    dt = time.perf_counter() - t0
    ratio = len(comp) / len(real_image)
    print(f"\nLZSS real image: {len(real_image)}->{len(comp)} ({ratio:.3f}), {dt:.2f}s")
    assert ratio < 0.9
    assert lzss.decompress(comp) == real_image
    if os.environ.get("LZSS_MAX_SECONDS"):
        assert dt < float(os.environ["LZSS_MAX_SECONDS"])


def _run_lzss(client: FakeClient, data: bytes, comp: bytes) -> None:
    asyncio.run(
        download_part(
            client,  # type: ignore[arg-type]
            address=0x08010000,
            data=data,
            compressed=comp,
            progress=lambda p, m: None,
            is_master=False,
        )
    )


def test_download_lzss_request_and_chunks() -> None:
    data = bytes(range(16)) * 300 + b"tail"
    comp = lzss.compress(data)
    assert len(comp) < len(data)
    client = FakeClient(1023)
    _run_lzss(client, data, comp)
    req = [r for r in client.requests if r[0] == 0x34]
    assert req == [bytes.fromhex("34 10 34 08 01 00 00") + len(data).to_bytes(3, "big")]
    transfers = [r for r in client.requests if r[0] == 0x36]
    assert [t[2:] for t in transfers] == build_chunks(comp, 1023)
    assert b"".join(t[2:] for t in transfers) == comp


def test_download_lzss_fallback_on_nrc() -> None:
    class Refuse(FakeClient):
        async def request(self, pdu: bytes, *, expect_response: bool = True) -> bytes:
            if pdu[:3] == b"\x34\x10\x34":
                self.requests.append(pdu)
                raise UdsNegativeResponse(0x34, 0x31)
            return await super().request(pdu)

    data = bytes(range(16)) * 300
    client = Refuse(1023)
    _run_lzss(client, data, lzss.compress(data))
    req = [r for r in client.requests if r[0] == 0x34]
    tail = bytes.fromhex("08 01 00 00") + len(data).to_bytes(3, "big")
    assert req == [b"\x34\x10\x34" + tail, b"\x34\x00\x34" + tail]
    transfers = [r for r in client.requests if r[0] == 0x36]
    assert b"".join(t[2:] for t in transfers) == data
