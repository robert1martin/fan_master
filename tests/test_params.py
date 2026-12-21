"""Tests for diag.heded and diag.params (real firmware files used when present)."""

from __future__ import annotations

import asyncio
import gzip
import json
import struct
import sys
import zlib
from pathlib import Path

import pytest

sys.path.insert(
    0, str(Path(__file__).resolve().parent.parent / "custom_components" / "fan_master")
)

from diag.heded import (
    FirmwareFileError,
    load_firmware,
    parse_firmware,
    save_slim,
)
from diag.params import (
    PARAM_ADDRESS,
    ParamBlockError,
    ParamSchema,
    ParamValueError,
    crc32_param,
    read_param_block,
)

WS = Path(r"D:\HA Workspace")
M = WS / "Proj_RoomFANHeatCooler_SW_Master/Workspace/RFHC_Master_APPL/RFHC_Master_APPL"
S = (
    WS
    / "Proj_RoomFANHeatCooler_SW_FANController/Workspace"
    / "RoomFANHeatCooler_APPL/RoomFANHeatCooler_APPL"
)
TARGETS = {
    "master": (
        M / "Build_Out/ECUData/RFHC_Master_ECU.heded",
        M / ".pio/build/L432KC_HSI/firmware.elf",
        11,
    ),
    "slave": (
        S / "Build_Out/ECUData/RoomFANHeatCoolerECU.heded",
        S / ".pio/build/L443CC_HSI/firmware.elf",
        9,
    ),
}
_CACHE: dict[str, object] = {}


def _fw(key: str):
    path = TARGETS[key][0]
    if not path.exists():
        pytest.skip(f"{path} missing")
    if key not in _CACHE:
        _CACHE[key] = load_firmware(path)
    return _CACHE[key]


def elf_symbol_bytes(path: Path, name: str) -> bytes:
    d = path.read_bytes()
    shoff = struct.unpack_from("<I", d, 0x20)[0]
    shentsize, shnum = struct.unpack_from("<HH", d, 0x2E)
    # (name, type, flags, addr, offset, size, link, info, align, entsize)
    secs = [
        struct.unpack_from("<IIIIIIIIII", d, shoff + i * shentsize)
        for i in range(shnum)
    ]
    sym = next(s for s in secs if s[1] == 2)
    strtab = secs[sym[6]]
    for i in range(sym[5] // 16):
        n, val, size, _info, _o, _shndx = struct.unpack_from(
            "<IIIBBH", d, sym[4] + i * 16
        )
        s = strtab[4] + n
        if d[s : d.index(b"\0", s)] == name.encode():
            for sec in secs:
                if sec[1] == 1 and sec[3] and sec[3] <= val < sec[3] + sec[5]:
                    o = sec[4] + val - sec[3]
                    return d[o : o + size]
            raise LookupError("no section for symbol")
    raise LookupError(name)


def test_crc_autosar_check_value():
    cfg = {
        "polynom": 0x1F4ACFB13,
        "init": 0xFFFFFFFF,
        "XorOutput": 0xFFFFFFFF,
        "ReflectedInput": True,
        "ReflectedOutput": True,
    }
    assert crc32_param(b"123456789", cfg) == 0x1697D06A


@pytest.mark.parametrize("key", ["master", "slave"])
def test_heded_real(key):
    fw = _fw(key)
    assert fw.ecu_id == TARGETS[key][2]
    assert fw.appl and zlib.crc32(fw.appl.data) == fw.appl.checksum
    assert fw.appl.parameter_cfg and fw.appl.build is not None
    assert "FBL" in fw.parts


def test_heded_slim_roundtrip(tmp_path):
    fw = _fw("master")
    p = tmp_path / "x.hedz"
    save_slim(fw, p)
    assert p.read_bytes()[:2] == b"\x1f\x8b"
    fw2 = load_firmware(p)
    assert fw2.appl.data == fw.appl.data and fw2.appl.version == fw.appl.version
    assert fw2.appl.build == fw.appl.build
    assert fw2.appl.parameter_cfg == fw.appl.parameter_cfg


def test_heded_errors(tmp_path):
    part = {
        "Name": "APPL",
        "Version": {
            "Major": 1,
            "Minor": 2,
            "Patch": 3,
            "Year": 2025,
            "Month": 1,
            "Day": 2,
            "Hour": 3,
            "Minute": 4,
            "Second": 5,
        },
        "Flashdata": {"Data": "0102", "Checksum": 1, "CheckChecksumOnTester": True},
        "DbgJson": {"x": 1},
    }
    obj = {"ECUId": 9, "ECUName": "x", "PublisherName": "p", "FlashParts": [part]}
    with pytest.raises(FirmwareFileError):
        parse_firmware(json.loads(json.dumps(obj)))
    part["Flashdata"]["Checksum"] = zlib.crc32(b"\x01\x02")
    fw = parse_firmware(obj)
    assert fw.appl.version == "1.2.3" and "DbgJson" not in part
    f = tmp_path / "a.hedz"
    f.write_bytes(gzip.compress(b"\xef\xbb\xbf" + json.dumps(obj).encode()))
    assert load_firmware(f).ecu_id == 9
    f.write_bytes(b"garbage")
    with pytest.raises(FirmwareFileError):
        load_firmware(f)


@pytest.mark.parametrize("key", ["master", "slave"])
def test_defaults_match_firmware(key):
    elf = TARGETS[key][1]
    if not elf.exists():
        pytest.skip("elf missing")
    schema = ParamSchema.from_config(_fw(key).appl.parameter_cfg)
    block = schema.build_block(schema.defaults())
    assert len(block) == schema.block_size
    fw_default = elf_symbol_bytes(elf, "DefaultParam")
    # DefaultParam is the Param_t struct: no header (magic/compat/hash), no CRC.
    crc_off = schema.block_config["CrcValue"]["offset"]
    hdr = schema.block_config["LayoutHash"]["offset"] + 4
    assert len(fw_default) == crc_off - hdr
    assert block[hdr:crc_off] == fw_default
    parsed = schema.parse_block(block)
    for p in schema.parameters:
        tol = p.scaling or 1e-6
        if isinstance(p.default, float | int) and not isinstance(p.default, bool):
            assert abs(parsed[p.name] - p.default) <= tol / 2 + 1e-9, p.name
        else:
            assert parsed[p.name] == p.default, p.name


def test_build_parse_and_errors():
    schema = ParamSchema.from_config(_fw("slave").appl.parameter_cfg)
    scaled = next(p for p in schema.parameters if p.scaling)
    vals = {scaled.name: 50.0}
    out = schema.parse_block(schema.build_block(vals))
    assert abs(out[scaled.name] - 50.0) < scaled.scaling
    with pytest.raises(ParamValueError):
        schema.build_block({scaled.name: 101})
    with pytest.raises(ParamValueError):
        schema.build_block({"nope": 1})
    block = bytearray(schema.build_block({}))
    block[10] ^= 1
    with pytest.raises(ParamBlockError, match="CRC"):
        schema.parse_block(bytes(block))
    schema.parse_block(bytes(block), verify=False)
    block[0] ^= 1
    with pytest.raises(ParamBlockError, match="MagicNumber"):
        schema.parse_block(bytes(block))
    with pytest.raises(ParamBlockError):
        schema.parse_block(b"\0" * 5)


def test_master_strings():
    schema = ParamSchema.from_config(_fw("master").appl.parameter_cfg)
    name = next(p.name for p in schema.parameters if p.type == "char[20]")
    assert schema.parse_block(schema.build_block({name: "Büro"}))[name] == "Büro"
    with pytest.raises(ParamValueError):
        schema.build_block({name: "x" * 20})


def test_param_address():
    assert PARAM_ADDRESS == {11: 0x0803D800, 9: 0x0803E800}


class FakeClient:
    def __init__(self, mem: bytes, base: int):
        self.mem, self.base, self.log = mem, base, []

    async def diagnostic_session(self, s):
        self.log.append(("session", s))

    def start_tester_present(self):
        self.log.append("tp")

    async def stop_tester_present(self):
        self.log.append("tp_stop")

    async def request(self, pdu):
        self.log.append(pdu)
        assert pdu[:2] == b"\x23\x44"
        a = int.from_bytes(pdu[2:6], "big") - self.base
        n = int.from_bytes(pdu[6:10], "big")
        return b"\x63" + self.mem[a : a + n]


def test_read_param_block_chunks():
    mem = bytes(range(256)) * 8
    c = FakeClient(mem, 0x0803D800)
    out = asyncio.run(read_param_block(c, 0x0803D800, 744, chunk=300))
    assert out == mem[:744]
    reqs = [x for x in c.log if isinstance(x, bytes)]
    assert len(reqs) == 3 and reqs[1][2:6] == (0x0803D800 + 300).to_bytes(4, "big")
    assert c.log[0] == ("session", 0x4F) and c.log[-1] == ("session", 0x01)
    assert c.log[-2] == "tp_stop"


def test_read_param_block_restores_session_on_error():
    class Bad(FakeClient):
        async def request(self, pdu):
            return b"\x63\x00"

    c = Bad(b"", 0)
    with pytest.raises(ValueError):
        asyncio.run(read_param_block(c, 0, 10))
    assert c.log[-1] == ("session", 0x01)


BUNDLED = sorted(
    (Path(__file__).parents[1] / "custom_components/fan_master/paramcfg").glob(
        "ecu*.json"
    )
)


def _extreme_values(p):
    """Values at the limits of a parameter (min, max, odd patterns)."""
    if p.type == "bool":
        return [True, False]
    if p.char_size is not None:
        return ["", "x" * (p.char_size - 1)]
    lo, hi = p.min, p.max
    if lo is None or hi is None:
        rng = {
            "uint8_t": (0, 0xFF),
            "int8_t": (-0x80, 0x7F),
            "uint16_t": (0, 0xFFFF),
            "int16_t": (-0x8000, 0x7FFF),
            "uint32_t": (0, 0xFFFFFFFF),
            "int32_t": (-0x80000000, 0x7FFFFFFF),
            "float": (-1e6, 1e6),
        }[p.type]
        f = p.scaling or 1
        lo = rng[0] * f if lo is None else lo
        hi = rng[1] * f if hi is None else hi
    return [lo, hi]


@pytest.mark.parametrize("cfg_file", BUNDLED, ids=lambda f: f.name)
def test_each_parameter_only_touches_its_own_bytes(cfg_file):
    """Writing any parameter (at its limits) changes only its own byte range.

    Guards against size/offset errors that would overwrite neighbours, e.g. a
    4-byte value written into a 2-byte slot.
    """
    schema = ParamSchema.from_config(json.loads(cfg_file.read_text("utf-8")))
    base = schema.build_block(schema.defaults())
    crc_off = schema.block_config["CrcValue"]["offset"]
    for p in schema.parameters:
        for value in _extreme_values(p):
            block = schema.build_block({p.name: value})
            assert len(block) == len(base) == schema.block_size
            diff = [i for i in range(crc_off) if block[i] != base[i]]
            assert all(p.offset <= i < p.offset + p.size for i in diff), (
                p.name,
                value,
                diff,
            )
            # round trip through the block yields a value at the same limit
            back = schema.parse_block(block)[p.name]
            if isinstance(value, float | int) and not isinstance(value, bool):
                assert abs(back - value) <= (p.scaling or abs(value) * 1e-6 + 1e-6)
            else:
                assert back == value


@pytest.mark.parametrize("cfg_file", BUNDLED, ids=lambda f: f.name)
def test_bundled_layout_is_consistent(cfg_file):
    """Bundled configs: sizes match types, no overlaps, all inside the block."""
    cfg = json.loads(cfg_file.read_text("utf-8"))
    schema = ParamSchema.from_config(cfg)  # runs _validate_layout
    assert schema.block_size == cfg["blockConfig"]["CrcValue"]["offset"] + 4


def test_layout_validation_rejects_bad_configs():
    cfg = json.loads(BUNDLED[0].read_text("utf-8"))
    p0 = min(cfg["parameters"], key=lambda p: p["Offset"])
    bad_size = json.loads(json.dumps(cfg))
    next(p for p in bad_size["parameters"] if p["FullName"] == p0["FullName"])[
        "Size"
    ] += 2
    with pytest.raises(ParamBlockError):
        ParamSchema.from_config(bad_size)
    overlap = json.loads(json.dumps(cfg))
    ps = sorted(overlap["parameters"], key=lambda p: p["Offset"])
    ps[1]["Offset"] = ps[0]["Offset"]
    with pytest.raises(ParamBlockError):
        ParamSchema.from_config(overlap)
    beyond = json.loads(json.dumps(cfg))
    max(beyond["parameters"], key=lambda p: p["Offset"])["Offset"] = beyond[
        "blockConfig"
    ]["CrcValue"]["offset"]
    with pytest.raises(ParamBlockError):
        ParamSchema.from_config(beyond)
