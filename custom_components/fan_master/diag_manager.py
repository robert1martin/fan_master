"""Serialises diagnostic jobs per host and keeps their state for the panel."""

from __future__ import annotations

import asyncio
import time
import uuid
from collections.abc import Awaitable, Callable
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant, callback

from .const import CONF_DIAG_PORT, DEFAULT_DIAG_PORT, DOMAIN
from .diag import DiagBusyError, DiagSession

JobCallback = Callable[[dict[str, Any] | None], None]


def get_diag_manager(hass: HomeAssistant) -> DiagManager:
    """Return the DiagManager of this Home Assistant instance."""
    return hass.data[f"{DOMAIN}_diag"]


class DiagManager:
    """Run one diagnostic job at a time and publish its state."""

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass
        self.current_job: dict[str, Any] | None = None
        self._locks: dict[str, asyncio.Lock] = {}
        self._subscribers: list[JobCallback] = []
        self._cache: dict[tuple[str, int], dict[str, Any]] = {}

    # -- cache -------------------------------------------------------------
    def cache_identification(
        self, entry_id: str, device: int, info: dict[str, Any]
    ) -> None:
        """Remember the last identification result."""
        self._cache[(entry_id, device)] = {"info": info, "timestamp": time.time()}

    def cached_identification(
        self, entry_id: str, device: int
    ) -> dict[str, Any] | None:
        """Return the last identification result (with timestamp) if known."""
        return self._cache.get((entry_id, device))

    # -- subscriptions -----------------------------------------------------
    @callback
    def subscribe(self, cb: JobCallback) -> Callable[[], None]:
        """Subscribe to job state changes; returns the unsubscribe function."""
        self._subscribers.append(cb)

        @callback
        def _unsub() -> None:
            if cb in self._subscribers:
                self._subscribers.remove(cb)

        return _unsub

    @callback
    def _notify(self) -> None:
        job = dict(self.current_job) if self.current_job else None
        for cb in list(self._subscribers):
            cb(job)

    @callback
    def update_progress(self, pct: float | None, message: str | None = None) -> None:
        """Update progress of the running job."""
        if self.current_job is None:
            return
        self.current_job["progress"] = pct
        if message is not None:
            self.current_job["message"] = message
        self._notify()

    # -- running jobs --------------------------------------------------------
    async def run[T](
        self,
        entry: ConfigEntry,
        func: Callable[[DiagSession], Awaitable[T]],
        *,
        kind: str,
        device: int,
        extra: dict[str, Any] | None = None,
    ) -> T:
        """Run ``func`` in an open session; raises DiagBusyError if busy."""
        host = entry.data[CONF_HOST]
        port = entry.options.get(CONF_DIAG_PORT, DEFAULT_DIAG_PORT)
        lock = self._locks.setdefault(host, asyncio.Lock())
        if lock.locked():
            raise DiagBusyError(f"{host}: another diagnostic job is running")
        async with lock:
            self.current_job = {
                "id": uuid.uuid4().hex[:8],
                "entry_id": entry.entry_id,
                "kind": kind,
                "device": device,
                "started": time.time(),
                "state": "running",
                "progress": None,
                "message": None,
                **(extra or {}),
            }
            self._notify()
            try:
                async with DiagSession(host, port) as session:
                    return await func(session)
            finally:
                self.current_job = None
                self._notify()
