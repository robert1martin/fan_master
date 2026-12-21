"""First-come-first-serve diagnostic session (port only occupied while needed)."""

from __future__ import annotations

import asyncio
import logging
from types import TracebackType
from typing import Self

from .transport import (
    DEFAULT_PORT,
    DiagBusyError,
    DiagConnectionError,
    DiagError,
    DiagPortBusyError,
    DiagTransport,
)
from .uds import UdsClient

__all__ = ["DiagBusyError", "DiagPortBusyError", "DiagSession"]

_LOGGER = logging.getLogger(__name__)

_LOCKS: dict[tuple[str, int], asyncio.Lock] = {}


class DiagSession:
    def __init__(
        self,
        host: str,
        port: int = DEFAULT_PORT,
        *,
        connect_timeout: float = 3.0,
        lock_timeout: float = 0.0,
        trace: bool = False,
    ) -> None:
        self.host = host
        self.port = port
        self.connect_timeout = connect_timeout
        self.lock_timeout = lock_timeout
        self.transport = DiagTransport()
        self.transport.trace = trace
        self._clients: dict[int, UdsClient] = {}
        self._lock: asyncio.Lock | None = None

    def client(self, subsystem_id: int = 0, **kwargs: float) -> UdsClient:
        if subsystem_id not in self._clients:
            self._clients[subsystem_id] = UdsClient(
                self.transport, subsystem_id, **kwargs
            )
        return self._clients[subsystem_id]

    async def reconnect(
        self, subsystem_id: int = 0, attempts: int = 10, delay: float = 1.0
    ) -> UdsClient:
        """Close the TCP link, wait and connect again (master reboot)."""
        for client in self._clients.values():
            await client.stop_tester_present()
        await self.transport.close()
        await asyncio.sleep(2.0)
        last: Exception | None = None
        for attempt in range(attempts):
            try:
                await self.transport.connect(self.host, self.port, self.connect_timeout)
                return self.client(subsystem_id)
            except DiagError as err:
                last = err
                _LOGGER.debug("Reconnect attempt %d failed: %s", attempt + 1, err)
                await asyncio.sleep(delay)
        raise DiagConnectionError(f"reconnect failed: {last}")

    async def __aenter__(self) -> Self:
        lock = _LOCKS.setdefault((self.host, self.port), asyncio.Lock())
        try:
            if self.lock_timeout <= 0:
                if lock.locked():
                    raise TimeoutError
                await lock.acquire()
            else:
                await asyncio.wait_for(lock.acquire(), self.lock_timeout)
        except TimeoutError as err:
            raise DiagBusyError(
                f"{self.host}:{self.port} diagnostic port in use"
            ) from err
        self._lock = lock
        try:
            await self.transport.connect(self.host, self.port, self.connect_timeout)
        except BaseException:
            await self._release()
            raise
        return self

    async def _release(self) -> None:
        await self.transport.close()
        if self._lock is not None:
            self._lock.release()
            self._lock = None

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        for c in self._clients.values():
            await c.stop_tester_present()
        await self._release()
