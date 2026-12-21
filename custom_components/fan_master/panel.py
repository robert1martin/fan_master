"""Sidebar panel of the Fan Master diagnostics."""

import json
from pathlib import Path

from homeassistant.components import panel_custom
from homeassistant.components.http import StaticPathConfig
from homeassistant.core import HomeAssistant

from .const import DOMAIN

PANEL_URL = "/fan_master_panel"
_FLAG = f"{DOMAIN}_panel_registered"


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
