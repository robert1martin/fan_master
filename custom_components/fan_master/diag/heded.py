"""Firmware container (.heded / .hedz) parsing. Pure Python, no HA imports."""

from __future__ import annotations

import gzip
import json
import zlib
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

GZIP_MAGIC = b"\x1f\x8b"


class FirmwareFileError(ValueError):
    """Invalid or corrupt firmware container."""


@dataclass
class FlashPart:
    name: str
    version: str
    build: datetime | None
    data: bytes
    checksum: int
    check_on_tester: bool
    parameter_cfg: dict[str, Any] | None = None


@dataclass
class FirmwareFile:
    ecu_id: int
    ecu_name: str
    publisher: str
    parts: dict[str, FlashPart] = field(default_factory=dict)

    @property
    def appl(self) -> FlashPart | None:
        return self.parts.get("APPL")


def _parse_part(p: dict[str, Any]) -> FlashPart:
    try:
        v = p["Version"]
        fd = p["Flashdata"]
        data = bytes.fromhex(fd["Data"])
        build: datetime | None
        try:
            build = datetime(
                v["Year"], v["Month"], v["Day"], v["Hour"], v["Minute"], v["Second"]
            )
        except (ValueError, TypeError):
            build = None
        part = FlashPart(
            name=p["Name"],
            version=f"{v['Major']}.{v['Minor']}.{v['Patch']}",
            build=build,
            data=data,
            checksum=int(fd["Checksum"]),
            check_on_tester=bool(fd.get("CheckChecksumOnTester", False)),
            parameter_cfg=p.get("ParameterCfg") or None,
        )
    except (KeyError, TypeError, ValueError) as err:
        raise FirmwareFileError(f"invalid flash part: {err!r}") from err
    if part.check_on_tester and zlib.crc32(data) != part.checksum:
        raise FirmwareFileError(
            f"{part.name}: CRC mismatch "
            f"(0x{zlib.crc32(data):08X} != 0x{part.checksum:08X})"
        )
    return part


def parse_firmware(obj: dict[str, Any]) -> FirmwareFile:
    try:
        fw = FirmwareFile(
            ecu_id=int(obj["ECUId"]),
            ecu_name=str(obj.get("ECUName", "")),
            publisher=str(obj.get("PublisherName", "")),
        )
        parts = obj["FlashParts"]
    except (KeyError, TypeError, ValueError, AttributeError) as err:
        raise FirmwareFileError(f"invalid firmware container: {err!r}") from err
    for p in parts:
        p.pop("DbgJson", None)
        part = _parse_part(p)
        fw.parts[part.name] = part
    if not fw.parts:
        raise FirmwareFileError("no flash parts")
    return fw


def parse_firmware_bytes(raw: bytes, name: str = "firmware") -> FirmwareFile:
    """Parse .heded (JSON) or .hedz (gzip JSON) bytes (sync; run in an executor)."""
    try:
        if raw[:2] == GZIP_MAGIC:
            raw = gzip.decompress(raw)
        obj = json.loads(raw.decode("utf-8-sig"))
    except (OSError, EOFError, zlib.error, ValueError) as err:
        raise FirmwareFileError(f"cannot read {name}: {err}") from err
    del raw
    if not isinstance(obj, dict):
        raise FirmwareFileError("not a firmware container")
    return parse_firmware(obj)


def load_firmware(path: str | Path) -> FirmwareFile:
    """Load a .heded/.hedz file (sync; run in an executor)."""
    return parse_firmware_bytes(Path(path).read_bytes(), str(path))


def save_slim(fw: FirmwareFile, path: str | Path) -> None:
    """Write a gzip JSON container without DbgJson (.hedz)."""
    obj = {
        "PublisherName": fw.publisher,
        "PublisherCompany": "",
        "ECUId": fw.ecu_id,
        "ECUName": fw.ecu_name,
        "FlashParts": [],
    }
    for p in fw.parts.values():
        major, minor, patch = (int(x) for x in p.version.split("."))
        b = p.build
        obj["FlashParts"].append(
            {
                "Name": p.name,
                "Version": {
                    "Major": major,
                    "Minor": minor,
                    "Patch": patch,
                    "Year": b.year if b else 0,
                    "Month": b.month if b else 0,
                    "Day": b.day if b else 0,
                    "Hour": b.hour if b else 0,
                    "Minute": b.minute if b else 0,
                    "Second": b.second if b else 0,
                },
                "Flashdata": {
                    "Data": p.data.hex().upper(),
                    "Checksum": p.checksum,
                    "CheckChecksumOnTester": p.check_on_tester,
                },
                "DbgJson": None,
                "ParameterCfg": p.parameter_cfg,
            }
        )
    Path(path).write_bytes(gzip.compress(json.dumps(obj).encode("utf-8"), 9))
