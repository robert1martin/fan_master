"""Tests for DTC names and status decoding."""

import sys
from pathlib import Path

sys.path.insert(
    0, str(Path(__file__).parent.parent / "custom_components" / "fan_master")
)

from diag.dtc_names import dtc_active, dtc_status_flags, dtc_text  # noqa: E402


def test_dtc_text() -> None:
    assert dtc_text(9, 0x000110) == "Humidity sensor communication error"
    assert dtc_text(11, 0x21) == "Ethernet NTP server not reachable"
    assert dtc_text(11, 0x110) == "Unknown DTC"
    assert dtc_text(None, 0x110) == "Unknown DTC"


def test_status_flags() -> None:
    assert dtc_status_flags(0x08) == ["confirmed"]
    assert dtc_status_flags(0x29) == [
        "testFailed",
        "confirmed",
        "testFailedSinceLastClear",
    ]
    assert dtc_active(0x09) and not dtc_active(0x08)
