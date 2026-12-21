"""WebSocket API used by the Fan Master diagnostics panel."""

from __future__ import annotations

import dataclasses
from collections.abc import Awaitable, Callable
from typing import Any

import probatio
from homeassistant.components import websocket_api
from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant, callback

from .const import DOMAIN
from .coordinator import slave_name
from .diag import DiagBusyError, DiagError, DiagSession, read_ecu_info
from .diag.dtc_names import dtc_active, dtc_status_flags, dtc_text
from .diag_manager import get_diag_manager

DID_SUPPLY_VOLTAGE = 0x0014
DID_RTC_BATTERY = 0x0050

DEVICE = probatio.All(probatio.Coerce(int), probatio.Range(min=0, max=30))


def _entry(hass: HomeAssistant, entry_id: str) -> ConfigEntry | None:
    entry = hass.config_entries.async_get_entry(entry_id)
    if (
        entry is None
        or entry.domain != DOMAIN
        or entry.state is not ConfigEntryState.LOADED
    ):
        return None
    return entry


def _info_dict(info: Any) -> dict[str, Any]:
    data = dataclasses.asdict(info)
    data["app_state_name"] = info.app_state_name
    if data.get("appl_build") is not None:
        data["appl_build"] = data["appl_build"].isoformat()
    return data


async def _identify(session: DiagSession, device: int) -> dict[str, Any]:
    client = session.client(device)
    result = _info_dict(await read_ecu_info(client))
    if device == 0:
        for key, did in (
            ("supply_voltage_mv", DID_SUPPLY_VOLTAGE),
            ("rtc_battery_mv", DID_RTC_BATTERY),
        ):
            try:
                result[key] = int.from_bytes((await client.read_did(did))[:2], "big")
            except (DiagError, TimeoutError):
                result[key] = None
    return result


async def _read_dtcs(session: DiagSession, device: int) -> list[dict[str, Any]]:
    client = session.client(device)
    device_id = (await read_ecu_info(client)).device_id
    return [
        {
            "code": f"{code:06X}",
            "text": dtc_text(device_id, code),
            "status": f"{status:02X}",
            "active": dtc_active(status),
            "flags": dtc_status_flags(status),
        }
        for code, status in await client.read_dtcs()
    ]


async def _clear_dtcs(session: DiagSession, device: int) -> bool:
    await session.client(device).request(bytes([0x14, 0xFF, 0xFF, 0xFF]))
    return True


async def _run(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
    kind: str,
    func: Callable[[DiagSession, int], Awaitable[Any]],
) -> Any:
    """Run a job; on failure send the mapped error and return None."""
    entry = _entry(hass, msg["entry_id"])
    if entry is None:
        connection.send_error(msg["id"], "not_found", "Unknown or unloaded entry")
        return None
    device = msg["device"]
    try:
        return await get_diag_manager(hass).run(
            entry, lambda session: func(session, device), kind=kind, device=device
        )
    except DiagBusyError as err:
        connection.send_error(msg["id"], "busy", str(err))
    except (DiagError, TimeoutError) as err:
        connection.send_error(msg["id"], "diag_failed", f"{type(err).__name__}: {err}")
    return None


@websocket_api.websocket_command(
    {probatio.Required("type"): "fan_master/diag/overview"}
)
@websocket_api.require_admin
@callback
def ws_overview(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """List all loaded entries with coordinator data (no device communication)."""
    manager = get_diag_manager(hass)
    result = []
    for entry in hass.config_entries.async_entries(DOMAIN):
        if entry.state is not ConfigEntryState.LOADED:
            continue
        coordinator = entry.runtime_data
        master = coordinator.data.master
        slaves = []
        for slave_id in sorted(coordinator.known_slaves):
            slave = coordinator.data.slaves.get(slave_id)
            slaves.append(
                {
                    "id": slave_id,
                    "name": slave_name(master, slave_id),
                    "sw_version": slave.sw_version if slave else None,
                    "comm_timeout": slave.comm_timeout if slave else True,
                    "dtc": slave.dtc if slave else None,
                    "rssi": slave.rssi_filtered if slave else None,
                    "identification": manager.cached_identification(
                        entry.entry_id, slave_id
                    ),
                }
            )
        result.append(
            {
                "entry_id": entry.entry_id,
                "title": entry.title,
                "host": entry.data[CONF_HOST],
                "master": {
                    "fbl_version": master.fbl_version,
                    "appl_version": master.appl_version,
                    "dtc": master.dtc,
                    "dataset_plausible": master.dataset_plausible,
                    "identification": manager.cached_identification(entry.entry_id, 0),
                },
                "slaves": slaves,
            }
        )
    connection.send_result(msg["id"], result)


_DEVICE_COMMAND = {
    probatio.Required("entry_id"): str,
    probatio.Required("device"): DEVICE,
}


@websocket_api.websocket_command(
    {probatio.Required("type"): "fan_master/diag/identify", **_DEVICE_COMMAND}
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_identify(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Read the identification of the master (0) or a slave."""
    result = await _run(hass, connection, msg, "identify", _identify)
    if result is not None:
        get_diag_manager(hass).cache_identification(
            msg["entry_id"], msg["device"], result
        )
        connection.send_result(msg["id"], result)


@websocket_api.websocket_command(
    {probatio.Required("type"): "fan_master/diag/dtcs", **_DEVICE_COMMAND}
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_dtcs(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Read the DTC memory."""
    result = await _run(hass, connection, msg, "read_dtcs", _read_dtcs)
    if result is not None:
        connection.send_result(msg["id"], result)


@websocket_api.websocket_command(
    {probatio.Required("type"): "fan_master/diag/dtcs_clear", **_DEVICE_COMMAND}
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_dtcs_clear(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Clear the DTC memory (UDS 0x14 FF FF FF)."""
    if await _run(hass, connection, msg, "clear_dtcs", _clear_dtcs):
        connection.send_result(msg["id"], {"cleared": True})


@websocket_api.websocket_command(
    {probatio.Required("type"): "fan_master/diag/subscribe_jobs"}
)
@websocket_api.require_admin
@callback
def ws_subscribe_jobs(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Send the current job state, then every change."""
    manager = get_diag_manager(hass)

    @callback
    def _forward(job: dict[str, Any] | None) -> None:
        connection.send_message(websocket_api.event_message(msg["id"], {"job": job}))

    connection.subscriptions[msg["id"]] = manager.subscribe(_forward)
    connection.send_result(msg["id"])
    _forward(dict(manager.current_job) if manager.current_job else None)


@callback
def async_register_websocket(hass: HomeAssistant) -> None:
    """Register all panel WebSocket commands."""
    for handler in (
        ws_overview,
        ws_identify,
        ws_dtcs,
        ws_dtcs_clear,
        ws_subscribe_jobs,
    ):
        websocket_api.async_register_command(hass, handler)
