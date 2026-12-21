"""Pure-asyncio UDS diagnostic client for the Fan Master (no Home Assistant imports)."""

from .session import DiagSession
from .transport import (
    DEFAULT_PORT,
    DiagBusyError,
    DiagConnectionError,
    DiagError,
    DiagPortBusyError,
    DiagTransport,
    FrameDecoder,
    crc16_x25,
    encode_frame,
)
from .uds import (
    EcuInfo,
    UdsClient,
    UdsError,
    UdsNegativeResponse,
    UdsTimeout,
    read_ecu_info,
)

__all__ = [
    "DEFAULT_PORT",
    "DiagBusyError",
    "DiagConnectionError",
    "DiagError",
    "DiagPortBusyError",
    "DiagSession",
    "DiagTransport",
    "EcuInfo",
    "FrameDecoder",
    "UdsClient",
    "UdsError",
    "UdsNegativeResponse",
    "UdsTimeout",
    "crc16_x25",
    "encode_frame",
    "read_ecu_info",
]
