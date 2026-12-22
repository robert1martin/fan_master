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

from .const import DOMAIN, expected_ecu_id
from .coordinator import slave_name
from .diag import DiagBusyError, DiagError, DiagSession, read_ecu_info
from .diag.dtc_names import dtc_active, dtc_status_flags, dtc_text
from .diag.fwstore import plan_bulk_targets
from .diag.heded import FirmwareFileError
from .diag.params import ParamBlockError, ParamValueError
from .diag_manager import get_diag_manager
from .firmware_jobs import (
    async_delete_firmware,
    async_flash,
    async_flash_all_slaves,
    async_list_firmware,
    async_load_firmware_file,
)
from .firmware_source import (
    FirmwareSourceError,
    async_fetch_latest,
    configured_kinds,
)
from .param_jobs import (
    async_backup_all,
    async_backup_params,
    async_list_backups,
    async_read_params,
    async_restore_backup,
    async_write_params,
    check_params,
)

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
    connection.send_result(
        msg["id"],
        {"version": hass.data.get(f"{DOMAIN}_version"), "entries": result},
    )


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
    {
        probatio.Required("type"): "fan_master/diag/identify_all",
        probatio.Required("entry_id"): str,
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_identify_all(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Identify the master and all known slaves in one diagnostic job."""
    entry = _entry(hass, msg["entry_id"])
    if entry is None:
        connection.send_error(msg["id"], "not_found", "Unknown or unloaded entry")
        return
    manager = get_diag_manager(hass)
    devices = [0, *sorted(entry.runtime_data.known_slaves)]

    async def _job(session: DiagSession) -> dict[int, dict[str, Any]]:
        results: dict[int, dict[str, Any]] = {}
        total = len(devices)
        for index, device in enumerate(devices, start=1):
            manager.update_progress(100.0 * (index - 1) / total, f"{index}/{total}")
            try:
                info = await _identify(session, device)
            except (DiagError, TimeoutError) as err:
                results[device] = {"error": f"{type(err).__name__}: {err}"}
            else:
                manager.cache_identification(entry.entry_id, device, info)
                results[device] = info
        manager.update_progress(100.0, f"{total}/{total}")
        return results

    try:
        results = await manager.run(entry, _job, kind="identify_all", device=0)
    except DiagBusyError as err:
        connection.send_error(msg["id"], "busy", str(err))
    except (DiagError, TimeoutError) as err:
        connection.send_error(msg["id"], "diag_failed", f"{type(err).__name__}: {err}")
    else:
        connection.send_result(msg["id"], {str(k): v for k, v in results.items()})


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


async def _param_call(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
    call: Callable[[ConfigEntry], Awaitable[Any]],
) -> None:
    entry = _entry(hass, msg["entry_id"])
    if entry is None:
        connection.send_error(msg["id"], "not_found", "Unknown or unloaded entry")
        return
    try:
        result = await call(entry)
    except DiagBusyError as err:
        connection.send_error(msg["id"], "busy", str(err))
    except (
        DiagError,
        ParamValueError,
        ParamBlockError,
        FirmwareFileError,
        TimeoutError,
    ) as err:
        connection.send_error(msg["id"], "diag_failed", f"{type(err).__name__}: {err}")
    else:
        connection.send_result(msg["id"], result)


@websocket_api.websocket_command(
    {probatio.Required("type"): "fan_master/diag/params_read", **_DEVICE_COMMAND}
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_params_read(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Read the parameter block with schema."""
    await _param_call(
        hass, connection, msg, lambda e: async_read_params(hass, e, msg["device"])
    )


@websocket_api.websocket_command(
    {
        probatio.Required("type"): "fan_master/diag/params_write",
        **_DEVICE_COMMAND,
        probatio.Required("changes"): dict,
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_params_write(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Write changed parameters (long running)."""
    await _param_call(
        hass,
        connection,
        msg,
        lambda e: async_write_params(hass, e, msg["device"], msg["changes"]),
    )


@websocket_api.websocket_command(
    {
        probatio.Required("type"): "fan_master/diag/params_check",
        **_DEVICE_COMMAND,
        probatio.Required("changes"): dict,
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_params_check(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Validate changes against the last read schema (no device access)."""
    entry = _entry(hass, msg["entry_id"])
    if entry is None:
        connection.send_error(msg["id"], "not_found", "Unknown or unloaded entry")
        return
    try:
        result = check_params(entry, msg["device"], msg["changes"])
    except KeyError:
        connection.send_error(msg["id"], "not_found", "read parameters first")
        return
    connection.send_result(msg["id"], result)


@websocket_api.websocket_command(
    {probatio.Required("type"): "fan_master/diag/params_backup", **_DEVICE_COMMAND}
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_params_backup(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Store a manual parameter backup (read only)."""
    await _param_call(
        hass, connection, msg, lambda e: async_backup_params(hass, e, msg["device"])
    )


@websocket_api.websocket_command(
    {
        probatio.Required("type"): "fan_master/diag/params_backup_all",
        probatio.Required("entry_id"): str,
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_params_backup_all(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Back up master and all slaves in one job."""
    await _param_call(hass, connection, msg, lambda e: async_backup_all(hass, e))


@websocket_api.websocket_command(
    {probatio.Required("type"): "fan_master/diag/params_backups", **_DEVICE_COMMAND}
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_params_backups(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """List parameter backups."""
    await _param_call(
        hass, connection, msg, lambda e: async_list_backups(hass, e, msg["device"])
    )


@websocket_api.websocket_command(
    {
        probatio.Required("type"): "fan_master/diag/params_restore",
        **_DEVICE_COMMAND,
        probatio.Required("filename"): str,
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_params_restore(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Restore a parameter backup."""
    await _param_call(
        hass,
        connection,
        msg,
        lambda e: async_restore_backup(hass, e, msg["device"], msg["filename"]),
    )


@websocket_api.websocket_command(
    {
        probatio.Required("type"): "fan_master/diag/firmware_list",
        probatio.Required("device"): probatio.All(
            probatio.Coerce(int), probatio.Range(min=0, max=30)
        ),
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_firmware_list(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """List stored firmware files compatible with the device slot only."""
    connection.send_result(
        msg["id"],
        await async_list_firmware(hass, expected_ecu_id(msg["device"])),
    )


@websocket_api.websocket_command(
    {
        probatio.Required("type"): "fan_master/diag/firmware_delete",
        probatio.Required("filename"): str,
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_firmware_delete(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Delete a stored firmware file."""
    try:
        await async_delete_firmware(hass, msg["filename"])
    except FirmwareFileError as err:
        connection.send_error(msg["id"], "diag_failed", str(err))
        return
    connection.send_result(msg["id"], {"deleted": True})


@websocket_api.websocket_command(
    {
        probatio.Required("type"): "fan_master/diag/firmware_fetch",
        probatio.Required("entry_id"): str,
        probatio.Required("kind"): probatio.In(["master", "slave"]),
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_firmware_fetch(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Download the newest firmware from the configured Git source and import it."""
    entry = _entry(hass, msg["entry_id"])
    if entry is None:
        connection.send_error(msg["id"], "not_found", "Unknown or unloaded entry")
        return
    try:
        result = await async_fetch_latest(hass, entry, msg["kind"])
    except FirmwareSourceError as err:
        connection.send_error(msg["id"], err.code, str(err))
        return
    connection.send_result(msg["id"], result)


@websocket_api.websocket_command(
    {
        probatio.Required("type"): "fan_master/diag/firmware_source_status",
        probatio.Required("entry_id"): str,
    }
)
@websocket_api.require_admin
@callback
def ws_firmware_source_status(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Which firmware sources are configured for the entry."""
    entry = _entry(hass, msg["entry_id"])
    if entry is None:
        connection.send_error(msg["id"], "not_found", "Unknown or unloaded entry")
        return
    connection.send_result(msg["id"], configured_kinds(entry))


@websocket_api.websocket_command(
    {
        probatio.Required("type"): "fan_master/diag/flash",
        **_DEVICE_COMMAND,
        probatio.Required("filename"): str,
        probatio.Required("include_fbl"): bool,
        probatio.Required("allow_downgrade"): bool,
        probatio.Optional("use_lzss", default=True): bool,
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_flash(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Flash firmware (optionally with bootloader) and migrate parameters."""
    await _param_call(
        hass,
        connection,
        msg,
        lambda e: async_flash(
            hass,
            e,
            msg["device"],
            msg["filename"],
            include_fbl=msg["include_fbl"],
            allow_downgrade=msg["allow_downgrade"],
            use_lzss=msg["use_lzss"],
        ),
    )


@websocket_api.websocket_command(
    {
        probatio.Required("type"): "fan_master/diag/flash_all_slaves_plan",
        probatio.Required("entry_id"): str,
        probatio.Required("filename"): str,
        probatio.Optional("only_outdated", default=True): bool,
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_flash_all_slaves_plan(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Read the bootloader versions of all online slaves and plan the bulk update."""
    entry = _entry(hass, msg["entry_id"])
    if entry is None:
        connection.send_error(msg["id"], "not_found", "Unknown or unloaded entry")
        return
    try:
        fw = await async_load_firmware_file(hass, msg["filename"])
    except FirmwareFileError as err:
        connection.send_error(msg["id"], "firmware_error", str(err))
        return
    if fw.appl is None or fw.ecu_id != expected_ecu_id(1):
        connection.send_error(msg["id"], "firmware_error", "not a fan controller file")
        return
    fbl_file = fw.parts.get("FBL")
    manager = get_diag_manager(hass)
    coordinator = entry.runtime_data
    slaves: list[dict[str, Any]] = []
    for sid in sorted(coordinator.known_slaves):
        s = coordinator.data.slaves.get(sid)
        slaves.append(
            {
                "id": sid,
                "sw_version": s.sw_version if s else None,
                "comm_timeout": s.comm_timeout if s else True,
                "fbl_version": None,
            }
        )
    notes: dict[int, str] = {}

    async def _job(session: DiagSession) -> None:
        online = [x for x in slaves if not x["comm_timeout"]]
        total = len(online)
        for index, slave in enumerate(online, start=1):
            manager.update_progress(100.0 * (index - 1) / total, f"{index}/{total}")
            try:
                info = await _identify(session, slave["id"])
            except (DiagError, TimeoutError) as err:
                notes[slave["id"]] = f"{type(err).__name__}: {err}"
            else:
                manager.cache_identification(entry.entry_id, slave["id"], info)
                slave["fbl_version"] = info.get("fbl_version")
        manager.update_progress(100.0, f"{total}/{total}")

    try:
        await manager.run(entry, _job, kind="identify_all", device=0)
    except DiagBusyError as err:
        connection.send_error(msg["id"], "busy", str(err))
        return
    except (DiagError, TimeoutError) as err:
        connection.send_error(msg["id"], "diag_failed", f"{type(err).__name__}: {err}")
        return
    plan = plan_bulk_targets(
        slaves,
        fw.appl.version,
        msg["only_outdated"],
        fbl_file.version if fbl_file else None,
    )
    for item in plan:
        item["note"] = notes.get(item["id"])
    connection.send_result(
        msg["id"],
        {
            "appl_version": fw.appl.version,
            "fbl_version": fbl_file.version if fbl_file else None,
            "plan": plan,
        },
    )


@websocket_api.websocket_command(
    {
        probatio.Required("type"): "fan_master/diag/flash_all_slaves",
        probatio.Required("entry_id"): str,
        probatio.Required("filename"): str,
        probatio.Optional("only_outdated", default=True): bool,
        probatio.Optional("use_lzss", default=True): bool,
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_flash_all_slaves(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Flash the application of all fan controllers (bootloader is never touched)."""
    await _param_call(
        hass,
        connection,
        msg,
        lambda e: async_flash_all_slaves(
            hass,
            e,
            msg["filename"],
            only_outdated=msg["only_outdated"],
            use_lzss=msg["use_lzss"],
        ),
    )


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
        ws_identify_all,
        ws_dtcs,
        ws_dtcs_clear,
        ws_subscribe_jobs,
        ws_params_read,
        ws_params_write,
        ws_params_check,
        ws_params_backup,
        ws_params_backup_all,
        ws_params_backups,
        ws_params_restore,
        ws_firmware_list,
        ws_firmware_delete,
        ws_firmware_fetch,
        ws_firmware_source_status,
        ws_flash,
        ws_flash_all_slaves,
        ws_flash_all_slaves_plan,
    ):
        websocket_api.async_register_command(hass, handler)
