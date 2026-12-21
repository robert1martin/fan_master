"""Tests for the firmware source file selection (diag.fwsource_util)."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(
    0, str(Path(__file__).resolve().parent.parent / "custom_components" / "fan_master")
)

from diag.fwsource_util import parse_heded_name, pick_latest


def test_parse_versioned() -> None:
    assert parse_heded_name("RFHC_Master_ECU_v0.9.0_2026-12-07.heded") == {
        "name": "RFHC_Master_ECU_v0.9.0_2026-12-07.heded",
        "version": "0.9.0",
        "date": "2026-12-07",
    }


def test_parse_unversioned() -> None:
    parsed = parse_heded_name("RFHC_Master_ECU.heded")
    assert parsed is not None
    assert parsed["version"] is None
    assert parsed["date"] is None


def test_parse_other_files() -> None:
    assert parse_heded_name("readme.md") is None
    assert parse_heded_name("RFHC_Master_ECU.hex") is None


def test_pick_latest_prefers_highest_version() -> None:
    names = [
        "RFHC_Master_ECU.heded",
        "RFHC_Master_ECU_v0.9.0_2026-12-07.heded",
        "RFHC_Master_ECU_v0.10.0_2026-11-01.heded",
        "RFHC_Master_ECU_v0.8.9_2026-12-20.heded",
    ]
    assert pick_latest(names) == "RFHC_Master_ECU_v0.10.0_2026-11-01.heded"


def test_pick_latest_same_version_uses_date() -> None:
    names = [
        "X_v1.2.3_2026-01-01.heded",
        "X_v1.2.3_2026-02-01.heded",
    ]
    assert pick_latest(names) == "X_v1.2.3_2026-02-01.heded"


def test_pick_latest_falls_back_to_unversioned() -> None:
    assert (
        pick_latest(["notes.txt", "RoomFANHeatCoolerECU.heded"])
        == "RoomFANHeatCoolerECU.heded"
    )


def test_pick_latest_none() -> None:
    assert pick_latest([]) is None
    assert pick_latest(["a.txt", "b.json"]) is None
