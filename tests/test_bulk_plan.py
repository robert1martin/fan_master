"""Tests for the bulk update planning helpers (diag.fwstore)."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(
    0, str(Path(__file__).resolve().parent.parent / "custom_components" / "fan_master")
)

from diag.fwstore import newest_firmware, plan_bulk_targets


def _slaves() -> list[dict]:
    return [
        {"id": 3, "sw_version": "1.2.0", "comm_timeout": False},
        {"id": 1, "sw_version": "1.1.0", "comm_timeout": False},
        {"id": 2, "sw_version": "1.1.0", "comm_timeout": True},
        {"id": 4, "sw_version": "1.3.0", "comm_timeout": False},
        {"id": 5, "sw_version": None, "comm_timeout": False},
    ]


def test_plan_only_outdated() -> None:
    plan = plan_bulk_targets(_slaves(), "1.2.0", True)
    assert [p["id"] for p in plan] == [1, 2, 3, 4, 5]
    got = {p["id"]: (p["action"], p["reason"]) for p in plan}
    assert got == {
        1: ("update", None),
        2: ("skip", "offline"),
        3: ("skip", "up_to_date"),
        4: ("skip", "newer_installed"),
        5: ("update", None),
    }


def test_plan_all_includes_same_version() -> None:
    got = {p["id"]: p["action"] for p in plan_bulk_targets(_slaves(), "1.2.0", False)}
    assert got[3] == "update"
    assert got[2] == "skip"
    assert got[4] == "skip"


def test_newest_firmware() -> None:
    files = [
        {"appl_version": "1.9.0", "appl_build": "2026-01-01T00:00:00"},
        {"appl_version": "1.10.0", "appl_build": "2025-01-01T00:00:00"},
        {"appl_version": None, "appl_build": None},
    ]
    assert newest_firmware(files)["appl_version"] == "1.10.0"
    assert newest_firmware([]) is None


def _fbl_slaves() -> list[dict]:
    return [
        {"id": 1, "sw_version": "1.1.0", "comm_timeout": False, "fbl_version": "1.0.0"},
        {"id": 2, "sw_version": "1.1.0", "comm_timeout": False, "fbl_version": "1.1.0"},
        {"id": 3, "sw_version": "1.1.0", "comm_timeout": False, "fbl_version": None},
        {"id": 4, "sw_version": "1.1.0", "comm_timeout": False},
        {"id": 5, "sw_version": "1.1.0", "comm_timeout": True, "fbl_version": "0.9.0"},
    ]


def test_plan_skips_slaves_with_other_bootloader() -> None:
    plan = plan_bulk_targets(_fbl_slaves(), "1.2.0", True, "1.1.0")
    got = {p["id"]: (p["action"], p["reason"]) for p in plan}
    assert got == {
        1: ("skip", "bootloader_differs"),  # older bootloader installed
        2: ("update", None),  # same bootloader
        3: ("update", None),  # unknown, re-checked by the flash job
        4: ("update", None),
        5: ("skip", "offline"),
    }
    assert plan[0]["fbl_version"] == "1.0.0"


def test_plan_newer_installed_bootloader_also_skipped() -> None:
    slaves = [
        {"id": 1, "sw_version": "1.1.0", "comm_timeout": False, "fbl_version": "2.0.0"}
    ]
    plan = plan_bulk_targets(slaves, "1.2.0", True, "1.1.0")
    assert plan[0]["reason"] == "bootloader_differs"


def test_plan_without_file_bootloader_ignores_installed_one() -> None:
    plan = plan_bulk_targets(_fbl_slaves(), "1.2.0", True, None)
    assert [p["action"] for p in plan] == ["update"] * 4 + ["skip"]
