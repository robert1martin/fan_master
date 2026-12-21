"""DTC names and UDS status decoding (no Home Assistant imports)."""

# Generated from the DTC_IDENTIFIER_* defines of the slave (device id 9) and
# master (device id 11) firmware (DTCHandler_ASW.hpp / DTCHandle_BSW.hpp).

SLAVE_DTCS = {
    0x001: "OTP not set or corrupted",
    0x004: "Dataset unplausible",
    0x006: "Secure boot disabled fbl",
    0x007: "Secure boot disabled appl",
    0x00A: "Under voltage",
    0x00B: "Over voltage",
    0x00C: "Power supply disconnected",
    0x010: "ECU defect NVM error",
    0x100: "Temperature sensor forerun signal unplausible",
    0x101: "Temperature sensor forerun short to GND",
    0x102: "Temperature sensor forerun short to VBAT or OL",
    0x103: "Temperature sensor return flow signal unplausible",
    0x104: "Temperature sensor return flow short to GND",
    0x105: "Temperature sensor return flow short to VBAT or OL",
    0x106: "Temperature sensor room signal unplausible",
    0x107: "Temperature sensor room short to GND",
    0x108: "Temperature sensor room short to VBAT or OL",
    0x109: "Temperature sensor supply below minimum",
    0x110: "Humidity sensor communication error",
    0x111: "Humidity sensor values implausible",
    0x120: "Fan short to GND",
    0x121: "Fan short to VBAT",
    0x122: "Fan 1 stuck",
    0x123: "Fan 2 stuck",
    0x124: "Fan 3 stuck",
    0x125: "Fan 4 stuck",
    0x126: "Fan 5 stuck",
    0x127: "Fan 6 stuck",
    0x128: "Fan 7 stuck",
    0x129: "Fan 8 stuck",
    0x12A: "Fan 9 stuck",
    0x12B: "Fan 10 stuck",
    0x12C: "Fan 11 stuck",
    0x12D: "Fan 1 RPM unplausible",
    0x12E: "Fan 2 RPM unplausible",
    0x12F: "Fan 3 RPM unplausible",
    0x130: "Fan 4 RPM unplausible",
    0x131: "Fan 5 RPM unplausible",
    0x132: "Fan 6 RPM unplausible",
    0x133: "Fan 7 RPM unplausible",
    0x134: "Fan 8 RPM unplausible",
    0x135: "Fan 9 RPM unplausible",
    0x136: "Fan 10 RPM unplausible",
    0x137: "Fan 11 RPM unplausible",
    0x138: "Fan 2 attached but not enabled in parameters",
    0x139: "Fan 3 attached but not enabled in parameters",
    0x13A: "Fan 4 attached but not enabled in parameters",
    0x13B: "Fan 5 attached but not enabled in parameters",
    0x13C: "Fan 6 attached but not enabled in parameters",
    0x13D: "Fan 7 attached but not enabled in parameters",
    0x13E: "Fan 8 attached but not enabled in parameters",
    0x13F: "Fan 9 attached but not enabled in parameters",
    0x140: "Fan 10 attached but not enabled in parameters",
    0x141: "Fan 11 attached but not enabled in parameters",
    0x142: "Fan shorted lines",
    0x200: "HF module timeout",
    0x201: "HF module config invalid",
    0x210: "Master or slave message timeout",
}

MASTER_DTCS = {
    0x001: "OTP not set or corrupted",
    0x004: "Dataset unplausible",
    0x006: "Secure boot disabled fbl",
    0x007: "Secure boot disabled appl",
    0x00A: "Under voltage",
    0x00B: "Over voltage",
    0x00C: "Power supply disconnected",
    0x00D: "Clock unplausible",
    0x00E: "Clock battery low",
    0x010: "ECU defect NVM error",
    0x020: "Ethernet W5500 HW error timeout",
    0x021: "Ethernet NTP server not reachable",
    0x200: "HF module timeout",
    0x201: "HF module config invalid",
}

DTC_NAMES: dict[int, dict[int, str]] = {9: SLAVE_DTCS, 11: MASTER_DTCS}

_STATUS_FLAGS = (
    "testFailed",
    "testFailedThisOperationCycle",
    "pending",
    "confirmed",
    "testNotCompletedSinceLastClear",
    "testFailedSinceLastClear",
    "testNotCompletedThisOperationCycle",
    "warningIndicatorRequested",
)


def dtc_text(device_id: int | None, code: int) -> str:
    """Return a readable name for a DTC (3-byte UDS code)."""
    names = DTC_NAMES.get(device_id, {}) if device_id is not None else {}
    if code in names:
        return names[code]
    if code & 0xFFFF in names:
        return names[code & 0xFFFF]
    return "Unknown DTC"


def dtc_status_flags(status: int) -> list[str]:
    """Names of the set ISO 14229 DTC status bits."""
    return [name for bit, name in enumerate(_STATUS_FLAGS) if status & (1 << bit)]


def dtc_active(status: int) -> bool:
    """A DTC is active when testFailed (bit 0) is set."""
    return bool(status & 0x01)
