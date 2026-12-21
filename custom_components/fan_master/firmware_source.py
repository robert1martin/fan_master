"""Fetch the newest firmware from a private Gitea server (API v1)."""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from typing import Any, Literal
from urllib.parse import quote

import aiohttp
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .const import (
    CONF_FIRMWARE_SOURCE,
    CONF_FW_BRANCH,
    CONF_FW_PATH,
    CONF_FW_REPOSITORY,
    CONF_FW_TOKEN,
    CONF_FW_URL,
    CONF_FW_USERNAME,
    DEFAULT_FW_BRANCH,
    ECU_ID_MASTER,
    ECU_ID_SLAVE,
)
from .diag.fwsource_util import parse_heded_name, pick_latest
from .diag.heded import FirmwareFileError
from .firmware_jobs import (
    async_delete_firmware,
    async_import_firmware,
    async_list_firmware,
)

_LOGGER = logging.getLogger(__name__)

LIST_TIMEOUT = aiohttp.ClientTimeout(total=30)
DOWNLOAD_TIMEOUT = aiohttp.ClientTimeout(total=300)
MAX_DOWNLOAD_BYTES = 64 * 1024 * 1024

_LOCKS: dict[str, asyncio.Lock] = {}

Kind = Literal["master", "slave"]
_ECU_FOR_KIND = {"master": ECU_ID_MASTER, "slave": ECU_ID_SLAVE}


class FirmwareSourceError(Exception):
    """Firmware source failure; ``code`` is one of the documented error codes.

    Codes: auth, not_found, no_file, cannot_connect, wrong_ecu, too_large,
    invalid_file, busy. The message never contains credentials.
    """

    def __init__(self, code: str, message: str | None = None) -> None:
        """Initialize with an error code and an (already masked) message."""
        super().__init__(message or code)
        self.code = code


@dataclass(frozen=True)
class GiteaSource:
    """Connection data of one firmware repository directory."""

    url: str
    owner_repo: str
    branch: str
    path: str
    username: str | None
    token: str | None

    def __repr__(self) -> str:
        """Representation without credentials."""
        return f"GiteaSource({self.url!r}, {self.owner_repo!r}, {self.branch!r})"

    @classmethod
    def from_options(cls, data: dict[str, Any] | None) -> GiteaSource | None:
        """Build a source from stored options; ``None`` if not configured."""
        if not data:
            return None
        url = str(data.get(CONF_FW_URL) or "").strip().rstrip("/")
        repo = str(data.get(CONF_FW_REPOSITORY) or "").strip().strip("/")
        if not url or not repo:
            return None
        return cls(
            url=url,
            owner_repo=repo,
            branch=str(data.get(CONF_FW_BRANCH) or DEFAULT_FW_BRANCH).strip(),
            path=str(data.get(CONF_FW_PATH) or "").strip().strip("/"),
            username=str(data.get(CONF_FW_USERNAME) or "").strip() or None,
            token=str(data.get(CONF_FW_TOKEN) or "") or None,
        )

    def mask(self, text: str) -> str:
        """Remove secrets from a text."""
        for secret in (self.token, self.username):
            if secret:
                text = text.replace(secret, "***")
        return text

    @property
    def auth(self) -> aiohttp.BasicAuth | None:
        """HTTP basic auth if a username is configured."""
        if self.username:
            return aiohttp.BasicAuth(self.username, self.token or "")
        return None

    @property
    def headers(self) -> dict[str, str]:
        """Token header if no username is configured."""
        if self.token and not self.username:
            return {"Authorization": f"token {self.token}"}
        return {}

    def api(self, route: str, path: str = "") -> str:
        """URL of a repository API route."""
        base = f"{self.url}/api/v1/repos/{quote(self.owner_repo, safe='/')}/{route}"
        return f"{base}/{quote(path, safe='/')}" if path else base


def get_source(entry: ConfigEntry, kind: str) -> GiteaSource | None:
    """The configured source of ``kind`` from the entry options."""
    stored = entry.options.get(CONF_FIRMWARE_SOURCE) or {}
    return GiteaSource.from_options(stored.get(kind))


def configured_kinds(entry: ConfigEntry) -> dict[str, bool]:
    """Which firmware sources are configured for an entry."""
    return {kind: get_source(entry, kind) is not None for kind in _ECU_FOR_KIND}


def _raise_for_status(status: int) -> None:
    if status in (401, 403):
        raise FirmwareSourceError("auth", "Authentication failed")
    if status == 404:
        raise FirmwareSourceError("not_found", "Repository, path or branch not found")
    if status >= 400:
        raise FirmwareSourceError("cannot_connect", f"HTTP error {status}")


async def async_list_candidates(
    hass: HomeAssistant, src: GiteaSource
) -> list[dict[str, Any]]:
    """List the ``.heded`` files of the source directory."""
    session = async_get_clientsession(hass)
    try:
        async with session.get(
            src.api("contents", src.path),
            params={"ref": src.branch},
            headers=src.headers,
            auth=src.auth,
            timeout=LIST_TIMEOUT,
        ) as resp:
            _raise_for_status(resp.status)
            payload = await resp.json(content_type=None)
    except FirmwareSourceError:
        raise
    except (aiohttp.ClientError, TimeoutError, ValueError) as err:
        raise FirmwareSourceError(
            "cannot_connect", src.mask(f"{type(err).__name__}: {err}")
        ) from None
    if not isinstance(payload, list):
        raise FirmwareSourceError("no_file", "Path is not a directory")
    out: list[dict[str, Any]] = []
    for item in payload:
        if not isinstance(item, dict) or item.get("type") != "file":
            continue
        parsed = parse_heded_name(str(item.get("name", "")))
        if parsed is None:
            continue
        out.append(
            {
                "name": parsed["name"],
                "version": parsed["version"],
                "date": parsed["date"],
                "size": item.get("size"),
            }
        )
    return out


def _latest(candidates: list[dict[str, Any]]) -> dict[str, Any]:
    name = pick_latest([c["name"] for c in candidates])
    if name is None:
        raise FirmwareSourceError("no_file", "No .heded file found")
    return next(c for c in candidates if c["name"] == name)


async def async_test_source(hass: HomeAssistant, src: GiteaSource) -> dict[str, Any]:
    """Validate a source: list the directory and return the newest candidate."""
    return _latest(await async_list_candidates(hass, src))


async def _download(hass: HomeAssistant, src: GiteaSource, name: str) -> bytes:
    session = async_get_clientsession(hass)
    path = f"{src.path}/{name}" if src.path else name
    buf = bytearray()
    try:
        async with session.get(
            src.api("raw", path),
            params={"ref": src.branch},
            headers=src.headers,
            auth=src.auth,
            timeout=DOWNLOAD_TIMEOUT,
        ) as resp:
            _raise_for_status(resp.status)
            async for chunk in resp.content.iter_chunked(1 << 20):
                buf += chunk
                if len(buf) > MAX_DOWNLOAD_BYTES:
                    raise FirmwareSourceError("too_large", "Firmware file too large")
    except FirmwareSourceError:
        raise
    except (aiohttp.ClientError, TimeoutError) as err:
        raise FirmwareSourceError(
            "cannot_connect", src.mask(f"{type(err).__name__}: {err}")
        ) from None
    return bytes(buf)


async def async_fetch_latest(
    hass: HomeAssistant, entry: ConfigEntry, kind: Kind
) -> dict[str, Any]:
    """Download and import the newest firmware of ``kind`` from the source."""
    src = get_source(entry, kind)
    if src is None:
        raise FirmwareSourceError("not_found", "Firmware source not configured")
    lock = _LOCKS.setdefault(entry.entry_id, asyncio.Lock())
    if lock.locked():
        raise FirmwareSourceError("busy", "A firmware download is already running")
    async with lock:
        ecu_id = _ECU_FOR_KIND[kind]
        latest = _latest(await async_list_candidates(hass, src))
        stored_before = await async_list_firmware(hass, ecu_id)
        if latest["version"] is not None:
            for stored in stored_before:
                if stored.get("appl_version") == latest["version"]:
                    return {
                        "status": "already_present",
                        **stored,
                        "source_file": latest["name"],
                    }
        size = latest.get("size")
        if isinstance(size, int) and size > MAX_DOWNLOAD_BYTES:
            raise FirmwareSourceError("too_large", "Firmware file too large")

        existing = {f["filename"] for f in stored_before}
        data = await _download(hass, src, latest["name"])
        try:
            summary = await async_import_firmware(hass, data, latest["name"])
        except FirmwareFileError as err:
            raise FirmwareSourceError("invalid_file", str(err)) from err
        finally:
            del data
        if summary["ecu_id"] != ecu_id:
            try:
                await async_delete_firmware(hass, summary["filename"])
            except FirmwareFileError:
                _LOGGER.debug("Could not remove wrong firmware", exc_info=True)
            raise FirmwareSourceError(
                "wrong_ecu",
                f"Firmware is for ECU {summary['ecu_id']}, expected {ecu_id}",
            )
        status = "already_present" if summary["filename"] in existing else "imported"
        return {"status": status, **summary, "source_file": latest["name"]}
