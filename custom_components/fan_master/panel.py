"""Sidebar panel of the Fan Master diagnostics."""

import json
import logging
from pathlib import Path

from aiohttp import BodyPartReader, web
from homeassistant.components import panel_custom
from homeassistant.components.http import (
    KEY_HASS,
    HomeAssistantView,
    StaticPathConfig,
)
from homeassistant.core import HomeAssistant

from .const import DOMAIN
from .diag.heded import FirmwareFileError
from .firmware_jobs import MAX_UPLOAD_BYTES, async_import_firmware

_LOGGER = logging.getLogger(__name__)

PANEL_URL = "/fan_master_panel"
_FLAG = f"{DOMAIN}_panel_registered"


class FirmwareUploadView(HomeAssistantView):
    """Admin-only streaming upload of .heded / .hedz firmware files."""

    url = "/api/fan_master/firmware"
    name = "api:fan_master:firmware"
    requires_auth = True

    async def post(self, request: web.Request) -> web.Response:
        """Receive a multipart upload (field ``file``), store and parse it."""
        user = request.get("hass_user")
        if user is None or not user.is_admin:
            return self.json_message("Admin required", 401)
        # multipart streaming bypasses the default body limit only when the
        # limit is raised explicitly (same approach as core file_upload).
        request._client_max_size = MAX_UPLOAD_BYTES + 1024 * 1024  # noqa: SLF001
        try:
            reader = await request.multipart()
            field = await reader.next()
            if (
                not isinstance(field, BodyPartReader)
                or field.name != "file"
                or not field.filename
            ):
                return self.json_message("Expected a file field", 400)
            buf = bytearray()
            while chunk := await field.read_chunk(1024 * 1024):
                buf += chunk
                if len(buf) > MAX_UPLOAD_BYTES:
                    return self.json_message("File too large", 413)
        except (web.HTTPException, ValueError) as err:
            _LOGGER.debug("Firmware upload failed: %s", err)
            return self.json_message("Invalid upload", 400)
        hass = request.app[KEY_HASS]
        try:
            summary = await async_import_firmware(hass, bytes(buf), field.filename)
        except FirmwareFileError as err:
            return self.json_message(str(err), 400)
        return self.json(summary)


async def async_register_panel(hass: HomeAssistant) -> None:
    """Serve the frontend module and add the admin-only sidebar entry (once)."""
    if hass.data.get(_FLAG):
        return
    hass.data[_FLAG] = True
    base = Path(__file__).parent
    version = await hass.async_add_executor_job(
        lambda: json.loads((base / "manifest.json").read_text(encoding="utf-8"))[
            "version"
        ]
    )
    hass.data[f"{DOMAIN}_version"] = version
    hass.http.register_view(FirmwareUploadView())
    await hass.http.async_register_static_paths(
        [StaticPathConfig(PANEL_URL, str(base / "frontend"), cache_headers=False)]
    )
    await panel_custom.async_register_panel(
        hass,
        frontend_url_path="fan-master",
        webcomponent_name="fan-master-panel",
        sidebar_title="Fan Master",
        sidebar_icon="mdi:fan",
        module_url=f"{PANEL_URL}/fan-master-panel.js?v={version}",
        require_admin=True,
        config={},
    )
