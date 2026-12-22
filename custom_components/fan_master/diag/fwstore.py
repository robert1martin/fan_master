"""Firmware file store helpers (pure Python, no Home Assistant imports)."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from .heded import FirmwareFile, FirmwareFileError, parse_firmware_bytes, save_slim

_NAME_RE = re.compile(
    r"^ecu(?P<ecu>\d+)_appl(?P<appl>\d+\.\d+\.\d+)(?:_fbl(?P<fbl>\d+\.\d+\.\d+))?"
    r"_(?P<build>\d{12}|nobuild)\.hedz$"
)
_SAFE_RE = re.compile(r"^[A-Za-z0-9_.\-]+\.hedz$")


def version_tuple(version: str | None) -> tuple[int, ...]:
    """'M.m.p' -> (M, m, p); unknown -> ()."""
    try:
        return tuple(int(x) for x in str(version).split("."))
    except ValueError:
        return ()


def compare_versions(new: str | None, installed: str | None) -> str:
    """'newer' | 'same' | 'older' | 'unknown' (file version vs installed)."""
    a, b = version_tuple(new), version_tuple(installed)
    if not a or not b:
        return "unknown"
    return "newer" if a > b else "older" if a < b else "same"


def newest_firmware(files: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Return the stored file with the highest APPL version (build breaks ties)."""
    candidates = [f for f in files if version_tuple(f.get("appl_version"))]
    if not candidates:
        return None
    return max(
        candidates,
        key=lambda f: (version_tuple(f["appl_version"]), f.get("appl_build") or ""),
    )


def plan_bulk_targets(
    slaves: list[dict[str, Any]],
    file_version: str | None,
    only_outdated: bool,
    file_fbl_version: str | None = None,
) -> list[dict[str, Any]]:
    """Decide per fan controller whether a bulk update touches it.

    ``slaves``: dicts with ``id``, ``sw_version`` (Modbus, may be None) and
    ``comm_timeout``; optionally ``fbl_version`` (diagnostic read, None = unknown).
    Returns one dict per slave (sorted by id) with ``id``, ``installed``,
    ``fbl_version``, ``action`` ("update" | "skip") and ``reason`` for skips
    ("offline" | "up_to_date" | "newer_installed" | "bootloader_differs").
    A file containing a bootloader (``file_fbl_version``) that differs from the
    known installed one must not be flashed as application only.
    """
    plan: list[dict[str, Any]] = []
    for slave in sorted(slaves, key=lambda s: s["id"]):
        installed = slave.get("sw_version")
        item: dict[str, Any] = {
            "id": slave["id"],
            "installed": installed,
            "fbl_version": slave.get("fbl_version"),
            "action": "update",
            "reason": None,
        }
        cmp = compare_versions(file_version, installed)
        if slave.get("comm_timeout"):
            item.update(action="skip", reason="offline")
        elif cmp == "older":
            item.update(action="skip", reason="newer_installed")
        elif only_outdated and cmp == "same":
            item.update(action="skip", reason="up_to_date")
        elif (
            file_fbl_version
            and item["fbl_version"]
            and item["fbl_version"] != file_fbl_version
        ):
            item.update(action="skip", reason="bootloader_differs")
        plan.append(item)
    return plan


def valid_filename(filename: str) -> bool:
    return (
        Path(filename).name == filename
        and ".." not in filename
        and _SAFE_RE.match(filename) is not None
    )


def firmware_filename(fw: FirmwareFile) -> str:
    appl = fw.appl
    if appl is None:
        raise FirmwareFileError("firmware contains no APPL part")
    fbl = fw.parts.get("FBL")
    stamp = f"{appl.build:%Y%m%d%H%M}" if appl.build else "nobuild"
    fbl_part = f"_fbl{fbl.version}" if fbl else ""
    return f"ecu{fw.ecu_id}_appl{appl.version}{fbl_part}_{stamp}.hedz"


def summary_of(fw: FirmwareFile, filename: str) -> dict[str, Any]:
    appl = fw.appl
    fbl = fw.parts.get("FBL")
    return {
        "filename": filename,
        "ecu_id": fw.ecu_id,
        "ecu_name": fw.ecu_name,
        "appl_version": appl.version if appl else None,
        "appl_build": appl.build.isoformat() if appl and appl.build else None,
        "fbl_version": fbl.version if fbl else None,
    }


def summary_from_filename(filename: str) -> dict[str, Any] | None:
    m = _NAME_RE.match(filename)
    if m is None:
        return None
    build = m["build"]
    iso = (
        f"{build[:4]}-{build[4:6]}-{build[6:8]}T{build[8:10]}:{build[10:12]}:00"
        if build != "nobuild"
        else None
    )
    return {
        "filename": filename,
        "ecu_id": int(m["ecu"]),
        "ecu_name": None,
        "appl_version": m["appl"],
        "appl_build": iso,
        "fbl_version": m["fbl"],
    }


def import_bytes(store: Path, data: bytes, filename: str) -> tuple[FirmwareFile, str]:
    """Parse ``data``, store it slim in ``store``; returns (firmware, stored name)."""
    fw = parse_firmware_bytes(data, filename)
    if fw.appl is None:
        raise FirmwareFileError("firmware contains no APPL part")
    store.mkdir(parents=True, exist_ok=True)
    name = firmware_filename(fw)
    tmp = store / (name + ".tmp")
    save_slim(fw, tmp)
    tmp.replace(store / name)
    return fw, name


def list_store(store: Path, device_id: int | None = None) -> list[dict[str, Any]]:
    """Summaries of stored files (from filenames), newest build first."""
    out: list[dict[str, Any]] = []
    if not store.is_dir():
        return out
    for path in store.glob("*.hedz"):
        s = summary_from_filename(path.name)
        if s is None or (device_id is not None and s["ecu_id"] != device_id):
            continue
        out.append(s)
    out.sort(key=lambda s: (s["appl_build"] or "", s["filename"]), reverse=True)
    return out
