"""TCP transport and framing for the Fan Master UDS diagnostic protocol (pure asyncio)."""

from __future__ import annotations

import asyncio
import contextlib
import logging

_LOGGER = logging.getLogger(__name__)

SYNC = 0x55
PROTOCOL_VERSION = 1
HEADER_LEN = 8
MAX_PDU_LEN = 1040
DEFAULT_PORT = 10000


class DiagError(Exception):
    """Base class for diagnostic errors."""


class DiagConnectionError(DiagError):
    """Socket level failure."""


class DiagBusyError(DiagError):
    """Diagnostic port is in use (by another HA job or an external tester)."""


class DiagPortBusyError(DiagBusyError, DiagConnectionError):
    """Device refused / dropped the connection (another tester is connected)."""


def _make_table() -> list[int]:
    table = []
    for i in range(256):
        crc = i
        for _ in range(8):
            crc = (crc >> 1) ^ 0x8408 if crc & 1 else crc >> 1
        table.append(crc)
    return table


_CRC_TABLE = _make_table()


def crc16_x25(data: bytes) -> int:
    """CRC-16/X-25 (poly 0x1021 reflected, init/xorout 0xFFFF)."""
    crc = 0xFFFF
    for b in data:
        crc = (crc >> 8) ^ _CRC_TABLE[(crc ^ b) & 0xFF]
    return crc ^ 0xFFFF


def encode_frame(subsystem_id: int, pdu: bytes) -> bytes:
    """Build a complete frame for ``pdu`` addressed to ``subsystem_id``."""
    if not 0 < len(pdu) <= MAX_PDU_LEN:
        raise ValueError(f"invalid PDU length {len(pdu)}")
    body = subsystem_id.to_bytes(2, "big") + b"\x00" + pdu
    crc = crc16_x25(body)
    length = len(pdu)
    return (
        bytes(
            [
                SYNC,
                (PROTOCOL_VERSION << 4) | ((length >> 8) & 0x03),
                length & 0xFF,
                crc >> 8,
                crc & 0xFF,
            ]
        )
        + body
    )


class FrameDecoder:
    """Incremental frame parser tolerant of partial/merged chunks and garbage."""

    def __init__(self) -> None:
        self._buf = bytearray()

    def feed(self, data: bytes) -> list[tuple[int, bytes]]:
        self._buf += data
        out: list[tuple[int, bytes]] = []
        while True:
            idx = self._buf.find(bytes([SYNC]))
            if idx < 0:
                self._buf.clear()
                break
            if idx:
                del self._buf[:idx]
            if len(self._buf) < HEADER_LEN:
                break
            length = ((self._buf[1] & 0x03) << 8) | self._buf[2]
            version = self._buf[1] >> 4
            if version != PROTOCOL_VERSION or length == 0:
                _LOGGER.debug("Bad header %s, resync", self._buf[:HEADER_LEN].hex())
                del self._buf[:1]
                continue
            total = HEADER_LEN + length
            if len(self._buf) < total:
                break
            frame = bytes(self._buf[:total])
            crc = (frame[3] << 8) | frame[4]
            if crc16_x25(frame[5:]) != crc:
                _LOGGER.debug("Bad CRC, dropping frame %s", frame.hex())
                del self._buf[:1]
                continue
            del self._buf[:total]
            out.append(((frame[5] << 8) | frame[6], frame[HEADER_LEN:]))
        return out


class DiagTransport:
    """Single TCP connection to the device diagnostic socket."""

    def __init__(self) -> None:
        self._reader: asyncio.StreamReader | None = None
        self._writer: asyncio.StreamWriter | None = None
        self._task: asyncio.Task[None] | None = None
        self._queue: asyncio.Queue[tuple[int, bytes] | None] = asyncio.Queue()
        self._decoder = FrameDecoder()
        self._connected = False
        self.trace = False  # log raw frames at INFO when True

    @property
    def connected(self) -> bool:
        return self._connected

    async def connect(
        self, host: str, port: int = DEFAULT_PORT, timeout: float = 3.0
    ) -> None:
        try:
            self._reader, self._writer = await asyncio.wait_for(
                asyncio.open_connection(host, port), timeout
            )
        except (ConnectionRefusedError, ConnectionResetError) as err:
            raise DiagPortBusyError(f"{host}:{port} refused connection") from err
        except (OSError, TimeoutError) as err:
            raise DiagConnectionError(
                f"cannot connect to {host}:{port}: {err}"
            ) from err
        self._connected = True
        self._decoder = FrameDecoder()
        self._queue = asyncio.Queue()
        self._task = asyncio.create_task(self._read_loop())
        # A busy device accepts and then drops immediately.
        try:
            item = await asyncio.wait_for(self._queue.get(), 0.5)
        except TimeoutError:
            return
        if item is None:
            await self.close()
            raise DiagPortBusyError(f"{host}:{port} closed connection immediately")
        self._queue.put_nowait(item)

    async def _read_loop(self) -> None:
        assert self._reader is not None
        try:
            while data := await self._reader.read(4096):
                if self.trace:
                    _LOGGER.info("RX raw %s", data.hex(" "))
                for item in self._decoder.feed(data):
                    self._queue.put_nowait(item)
        except (OSError, asyncio.IncompleteReadError) as err:
            _LOGGER.debug("Read error: %s", err)
        finally:
            self._connected = False
            self._queue.put_nowait(None)

    async def close(self) -> None:
        self._connected = False
        if self._task:
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await self._task
            self._task = None
        if self._writer:
            self._writer.close()
            with contextlib.suppress(OSError, asyncio.CancelledError):
                await self._writer.wait_closed()
            self._writer = None
        self._reader = None

    async def send(self, subsystem_id: int, pdu: bytes) -> None:
        if not self._connected or self._writer is None:
            raise DiagConnectionError("not connected")
        frame = encode_frame(subsystem_id, pdu)
        if self.trace:
            _LOGGER.info("TX raw %s", frame.hex(" "))
        try:
            self._writer.write(frame)
            await self._writer.drain()
        except OSError as err:
            self._connected = False
            raise DiagConnectionError(f"send failed: {err}") from err

    async def receive(self, subsystem_id: int, timeout: float) -> bytes:
        """Return next PDU for ``subsystem_id``; raises TimeoutError on timeout."""
        loop = asyncio.get_running_loop()
        deadline = loop.time() + timeout
        while True:
            remaining = deadline - loop.time()
            if remaining <= 0:
                raise TimeoutError
            item = await asyncio.wait_for(self._queue.get(), remaining)
            if item is None:
                self._queue.put_nowait(None)
                raise DiagConnectionError("connection closed by device")
            sub, pdu = item
            if sub == subsystem_id:
                return pdu
            _LOGGER.debug("Ignoring frame for subsystem %s", sub)
