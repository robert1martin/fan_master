"""Parameter block (build/parse) and UDS read. Pure Python, no HA imports.

Mirrors the firmware build tool (Param_File.generateParameterDownloadBlock):
little-endian, gaps zero-filled, scaled ints rounded half away from zero,
CRC over everything before the CRC field.
"""

from __future__ import annotations

import struct
from dataclasses import dataclass
from typing import Any

from .uds import UdsClient

# Parameter page address per device id (master 11, slave 9); page size 0x800.
PARAM_ADDRESS: dict[int, int] = {11: 0x0803D800, 9: 0x0803E800}
PARAM_PAGE_SIZE = 0x800

SESSION_DEFAULT = 0x01
SESSION_DEVELOPMENT = 0x4F
SID_READ_MEMORY = 0x23
ADDR_LEN_FORMAT = 0x44
# DIAG_*_UDS_READBYADDRESS_MAXSIZE = 1024 (ETH/USB/CC1101); buffer 1040.
MAX_READ_CHUNK = 1024

_FMT = {
    "bool": "?",
    "uint8_t": "B",
    "int8_t": "b",
    "uint16_t": "H",
    "int16_t": "h",
    "uint32_t": "I",
    "int32_t": "i",
    "float": "f",
}
_INT_RANGE = {
    "uint8_t": (0, 0xFF),
    "int8_t": (-0x80, 0x7F),
    "uint16_t": (0, 0xFFFF),
    "int16_t": (-0x8000, 0x7FFF),
    "uint32_t": (0, 0xFFFFFFFF),
    "int32_t": (-0x80000000, 0x7FFFFFFF),
}


_HEADER_FIELDS = {"MagicNumber": 2, "CompatibilityIndex": 2, "LayoutHash": 4}


class ParamValueError(ValueError):
    """Invalid parameter value / unknown parameter."""


class ParamBlockError(ValueError):
    """Parameter block failed validation."""


def crc32_param(data: bytes, cfg: dict[str, Any]) -> int:
    """Generic 32-bit CRC as configured in blockConfig.CrcValue."""
    c = cfg["blockConfig"]["CrcValue"] if "blockConfig" in cfg else cfg
    poly = c["polynom"] & 0xFFFFFFFF
    crc = c.get("init", 0xFFFFFFFF) & 0xFFFFFFFF
    refin = c.get("ReflectedInput", True)
    refout = c.get("ReflectedOutput", True)
    if refin:
        rpoly = int(f"{poly:032b}"[::-1], 2)
        for b in data:
            crc ^= b
            for _ in range(8):
                crc = (crc >> 1) ^ rpoly if crc & 1 else crc >> 1
    else:
        for b in data:
            crc ^= b << 24
            for _ in range(8):
                crc = ((crc << 1) ^ poly) & 0xFFFFFFFF if crc & 0x80000000 else crc << 1
                crc &= 0xFFFFFFFF
    if refin != refout:
        crc = int(f"{crc:032b}"[::-1], 2)
    return crc ^ (c.get("XorOutput", 0xFFFFFFFF) & 0xFFFFFFFF)


@dataclass
class ParamDef:
    name: str
    type: str
    size: int
    offset: int
    default: Any
    unit: str | None = None
    doc: str | None = None
    scaling: float | None = None
    min: float | None = None
    max: float | None = None
    scaling_offset: float | None = None

    @property
    def char_size(self) -> int | None:
        if self.type.startswith("char[") and self.type.endswith("]"):
            return int(self.type[5:-1])
        return None

    def encode(self, value: Any) -> bytes:
        if (n := self.char_size) is not None:
            raw = str(value).encode("utf-8")
            if len(raw) >= n:
                raise ParamValueError(f"{self.name}: string too long (max {n - 1})")
            return raw.ljust(n, b"\0")
        if self.type not in _FMT:
            raise ParamValueError(f"{self.name}: unsupported type {self.type}")
        if self.type == "bool":
            return b"\x01" if value else b"\x00"
        if isinstance(value, bool) or not isinstance(value, int | float):
            raise ParamValueError(f"{self.name}: invalid value {value!r}")
        if self.min is not None and value < self.min:
            raise ParamValueError(f"{self.name}: {value} < min {self.min}")
        if self.max is not None and value > self.max:
            raise ParamValueError(f"{self.name}: {value} > max {self.max}")
        raw = value
        if self.scaling_offset is not None:
            raw -= self.scaling_offset
        if self.scaling is not None:
            raw /= self.scaling
        if self.type in _INT_RANGE:
            lo, hi = _INT_RANGE[self.type]
            if raw < lo or raw > hi:
                raise ParamValueError(f"{self.name}: raw {raw} outside {self.type}")
            raw = int(raw - 0.5 if raw < 0 else raw + 0.5)  # half away from zero
            if raw > hi or raw < lo:
                raise ParamValueError(f"{self.name}: raw {raw} outside {self.type}")
        return struct.pack("<" + _FMT[self.type], raw)

    def decode(self, data: bytes) -> Any:
        if self.char_size is not None:
            return data.split(b"\0", 1)[0].decode("utf-8", errors="replace")
        raw = struct.unpack("<" + _FMT[self.type], data)[0]
        if self.scaling is not None or self.scaling_offset is not None:
            raw = raw * (self.scaling if self.scaling is not None else 1) + (
                self.scaling_offset or 0
            )
        return raw


def effective_value(param: ParamDef, value: Any) -> Any:
    """Value the device will hold after writing ``value`` (encode/decode round trip).

    Raises ParamValueError for invalid values, exactly like ``ParamDef.encode``.
    """
    return param.decode(param.encode(value))


class ParamSchema:
    def __init__(self, cfg: dict[str, Any]) -> None:
        self.cfg = cfg
        self.block_config: dict[str, Any] = cfg["blockConfig"]
        self.parameters: list[ParamDef] = []
        self._by_name: dict[str, ParamDef] = {}

    @classmethod
    def from_config(cls, cfg: dict[str, Any]) -> ParamSchema:
        try:
            self = cls(cfg)
            for p in sorted(cfg["parameters"], key=lambda x: x["Offset"]):
                d = ParamDef(
                    name=p["FullName"],
                    type=p["Type"],
                    size=p["Size"],
                    offset=p["Offset"],
                    default=p["Default"],
                    unit=p.get("Unit"),
                    doc=p.get("BriefDoc"),
                    scaling=p.get("ScalingFactor"),
                    min=p.get("MinScaledValue"),
                    max=p.get("MaxScaledValue"),
                    scaling_offset=p.get("ScalingOffset"),
                )
                self.parameters.append(d)
                self._by_name[d.name] = d
            _ = self.block_config["CrcValue"]["offset"]
        except (KeyError, TypeError) as err:
            raise ParamBlockError(f"invalid parameter config: {err!r}") from err
        self._validate_layout()
        return self

    def _validate_layout(self) -> None:
        """Reject configs whose layout could write outside a parameter's bytes.

        Every parameter must have the byte size of its type, lie completely
        between the header and the CRC and must not overlap any other field.
        """
        bc = self.block_config
        crc_off = bc["CrcValue"]["offset"]
        header_end = max(bc[k]["offset"] + bc[k]["size"] for k in _HEADER_FIELDS)
        for key, size in _HEADER_FIELDS.items():
            if bc[key]["size"] != size:
                raise ParamBlockError(f"{key}: size {bc[key]['size']} != {size}")
        if bc["CrcValue"].get("size", 4) != 4:
            raise ParamBlockError("CrcValue: size must be 4")
        end = header_end
        for p in self.parameters:  # sorted by offset
            expected = p.char_size or struct.calcsize("<" + _FMT.get(p.type, "x"))
            if p.type not in _FMT and p.char_size is None:
                raise ParamBlockError(f"{p.name}: unsupported type {p.type}")
            if p.size != expected:
                raise ParamBlockError(
                    f"{p.name}: size {p.size} does not match type {p.type}"
                )
            if p.offset < end:
                raise ParamBlockError(f"{p.name}: overlaps previous field @{p.offset}")
            end = p.offset + p.size
            if end > crc_off:
                raise ParamBlockError(f"{p.name}: ends at {end} beyond CRC @{crc_off}")

    def param(self, name: str) -> ParamDef | None:
        return self._by_name.get(name)

    @property
    def block_size(self) -> int:
        c = self.block_config["CrcValue"]
        return c["offset"] + c.get("size", 4)

    def defaults(self) -> dict[str, Any]:
        return {p.name: p.default for p in self.parameters}

    def build_block(self, values: dict[str, Any]) -> bytes:
        if unknown := set(values) - set(self._by_name):
            raise ParamValueError(f"unknown parameters: {sorted(unknown)}")
        bc = self.block_config
        buf = bytearray(self.block_size)
        for key, fmt in (
            ("MagicNumber", "<H"),
            ("CompatibilityIndex", "<H"),
            ("LayoutHash", "<I"),
        ):
            struct.pack_into(fmt, buf, bc[key]["offset"], bc[key]["value"])
        for p in self.parameters:
            raw = p.encode(values.get(p.name, p.default))
            if len(raw) != p.size:
                raise ParamValueError(f"{p.name}: encoded size {len(raw)} != {p.size}")
            buf[p.offset : p.offset + p.size] = raw
        off = bc["CrcValue"]["offset"]
        struct.pack_into("<I", buf, off, crc32_param(bytes(buf[:off]), self.cfg))
        return bytes(buf)

    def parse_block(self, data: bytes, *, verify: bool = True) -> dict[str, Any]:
        if len(data) < self.block_size:
            raise ParamBlockError(f"block too short: {len(data)} < {self.block_size}")
        data = bytes(data[: self.block_size])
        if verify:
            bc = self.block_config
            for key, fmt in (
                ("MagicNumber", "<H"),
                ("CompatibilityIndex", "<H"),
                ("LayoutHash", "<I"),
            ):
                got = struct.unpack_from(fmt, data, bc[key]["offset"])[0]
                if got != bc[key]["value"]:
                    raise ParamBlockError(
                        f"{key} mismatch: 0x{got:X} != 0x{bc[key]['value']:X}"
                    )
            off = bc["CrcValue"]["offset"]
            crc = struct.unpack_from("<I", data, off)[0]
            if crc != (exp := crc32_param(data[:off], self.cfg)):
                raise ParamBlockError(f"CRC mismatch: 0x{crc:08X} != 0x{exp:08X}")
        return {
            p.name: p.decode(data[p.offset : p.offset + p.size])
            for p in self.parameters
        }


async def read_param_block(
    client: UdsClient, address: int, size: int, chunk: int = MAX_READ_CHUNK
) -> bytes:
    """Read memory via development session + ReadMemoryByAddress (0x23, 0x44)."""
    out = bytearray()
    await client.diagnostic_session(SESSION_DEVELOPMENT)
    client.start_tester_present()
    try:
        while len(out) < size:
            n = min(chunk, size - len(out))
            req = (
                bytes([SID_READ_MEMORY, ADDR_LEN_FORMAT])
                + (address + len(out)).to_bytes(4, "big")
                + n.to_bytes(4, "big")
            )
            resp = await client.request(req)
            if resp[:1] != b"\x63" or len(resp) != n + 1:
                raise ValueError(f"bad ReadMemoryByAddress response: {resp[:8].hex()}")
            out += resp[1:]
    finally:
        await client.stop_tester_present()
        try:
            await client.diagnostic_session(SESSION_DEFAULT)
        except Exception:  # noqa: BLE001, S110 - best effort restore
            pass
    return bytes(out)
