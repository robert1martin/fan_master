"""Firmware store, import and flash job (FBL + APPL + parameter migration)."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.dispatcher import async_dispatcher_send

from .const import DOMAIN, ECU_ID_SLAVE, expected_ecu_id
from .coordinator import slave_name
from .diag import (
    DiagBusyError,
    DiagError,
    DiagSession,
    UdsClient,
    lzss,
    read_ecu_info,
)
from .diag.flasher import (
    ADDR_APPL,
    ADDR_FBL,
    FlashError,
    download_part,
    secureboot_trailer,
)
from .diag.fwstore import (
    compare_versions,
    import_bytes,
    list_store,
    plan_bulk_targets,
    summary_of,
    valid_filename,
)
from .diag.heded import FirmwareFile, FirmwareFileError, load_firmware
from .diag.params import ParamSchema
from .diag_manager import get_diag_manager
from .param_jobs import (
    _backup_device_values,
    _dataset_rejected,
    _read_device_block,
    _wait_for_application,
    check_master_plausible,
    register_param_config,
    target_layout,
    write_block_in_session,
)

_LOGGER = logging.getLogger(__name__)

FIRMWARE_DIR_NAME = ("fan_master", "firmware")
MAX_UPLOAD_BYTES = 64 * 1024 * 1024
PROGRESS_FBL = (0.0, 45.0)
PROGRESS_APPL_AFTER_FBL = (45.0, 90.0)
PROGRESS_APPL_ONLY = (0.0, 90.0)
PROGRESS_PARAMS = (90.0, 100.0)

SIGNAL_FIRMWARE_CHANGED = "fan_master_firmware_changed"
_BULK_KEY = f"{DOMAIN}_bulk_running"


class BootloaderMismatchError(FlashError):
    """The firmware file carries a different bootloader than the device has."""

    def __init__(self, installed: str | None, file: str | None) -> None:
        self.installed = installed
        self.file = file
        super().__init__(
            f"bootloader {installed} differs from file {file} - "
            "flash individually incl. bootloader"
        )


def _store(hass: HomeAssistant) -> Path:
    return Path(hass.config.path(*FIRMWARE_DIR_NAME))


async def async_import_firmware(
    hass: HomeAssistant, data: bytes, filename: str
) -> dict[str, Any]:
    """Parse and store an uploaded .heded/.hedz file; register its parameter config."""
    fw, name = await hass.async_add_executor_job(
        import_bytes, _store(hass), data, filename
    )
    appl = fw.appl
    assert appl is not None
    if appl.parameter_cfg:
        await register_param_config(hass, fw.ecu_id, appl.version, appl.parameter_cfg)
    async_dispatcher_send(hass, SIGNAL_FIRMWARE_CHANGED)
    return summary_of(fw, name)


async def async_list_firmware(
    hass: HomeAssistant, device_id: int
) -> list[dict[str, Any]]:
    """Stored firmware files (newest build first) of exactly one ECU id."""
    return await hass.async_add_executor_job(list_store, _store(hass), device_id)


async def async_delete_firmware(hass: HomeAssistant, filename: str) -> None:
    """Delete a stored firmware file."""
    if not valid_filename(filename):
        raise FirmwareFileError("invalid firmware filename")
    path = _store(hass) / filename

    def _delete() -> None:
        if not path.is_file():
            raise FirmwareFileError("firmware file not found")
        path.unlink()

    await hass.async_add_executor_job(_delete)
    async_dispatcher_send(hass, SIGNAL_FIRMWARE_CHANGED)


def _load(hass: HomeAssistant, filename: str) -> Any:
    if not valid_filename(filename):
        raise FirmwareFileError("invalid firmware filename")
    path = _store(hass) / filename
    if not path.is_file():
        raise FirmwareFileError("firmware file not found")
    return hass.async_add_executor_job(load_firmware, path)


async def async_load_firmware_file(hass: HomeAssistant, filename: str) -> FirmwareFile:
    """Load a stored firmware file (raises FirmwareFileError)."""
    return await _load(hass, filename)


def _new_layout(fw: FirmwareFile) -> str | None:
    cfg = fw.appl.parameter_cfg if fw.appl else None
    if not cfg:
        return None
    layout = ParamSchema.from_config(cfg).block_config["LayoutHash"]["value"]
    return f"{layout:08x}"


async def async_flash(
    hass: HomeAssistant,
    entry: ConfigEntry,
    device: int,
    filename: str,
    *,
    include_fbl: bool,
    allow_downgrade: bool,
    use_lzss: bool = True,
    job_extra: dict[str, Any] | None = None,
    require_matching_fbl: bool = False,
) -> dict[str, Any]:
    """Flash (FBL +) APPL of ``device`` and migrate its parameters (one job).

    ``require_matching_fbl``: refuse (BootloaderMismatchError, before any
    download) to flash the application alone if the file contains a bootloader
    whose version differs from the installed one.
    """
    manager = get_diag_manager(hass)
    coordinator = getattr(entry, "runtime_data", None)
    fw: FirmwareFile = await _load(hass, filename)
    # Hard check before any device access: device 0 is the master, 1..30 are
    # fan controllers - never send a firmware of the other ECU type.
    if fw.ecu_id != expected_ecu_id(device):
        raise FirmwareFileError(
            f"firmware is for ECU {fw.ecu_id} ({fw.ecu_name}), "
            f"device {device} requires ECU {expected_ecu_id(device)}"
        )
    appl = fw.appl
    if appl is None:
        raise FirmwareFileError("firmware contains no APPL part")
    fbl = fw.parts.get("FBL")
    if include_fbl and fbl is None:
        raise FirmwareFileError("firmware file contains no bootloader (FBL)")
    if appl.parameter_cfg:
        await register_param_config(hass, fw.ecu_id, appl.version, appl.parameter_cfg)
    new_layout = _new_layout(fw) or await target_layout(hass, fw.ecu_id, appl.version)

    # Images (incl. SecureBoot trailer) as sent by the vendor tool; LZSS is
    # computed up front in an executor (CPU bound, takes seconds).
    fbl_data = fbl.data + secureboot_trailer(fbl.checksum) if fbl else b""
    appl_data = appl.data + secureboot_trailer(appl.checksum)
    fbl_lzss: bytes | None = None
    appl_lzss: bytes | None = None
    if use_lzss:
        if include_fbl and fbl is not None:
            fbl_lzss = await hass.async_add_executor_job(lzss.compress, fbl_data)
        appl_lzss = await hass.async_add_executor_job(lzss.compress, appl_data)

    async def _job(session: DiagSession) -> dict[str, Any]:
        client = session.client(device)
        is_master = device == 0

        async def _reconnect() -> UdsClient:
            return await session.reconnect()

        # 1. identify and check
        manager.update_progress(0, "check")
        info = await read_ecu_info(client)
        if info.device_id != fw.ecu_id:
            raise FlashError(
                f"firmware is for ECU {fw.ecu_id}, device reports {info.device_id}"
            )
        if (
            not allow_downgrade
            and compare_versions(appl.version, info.appl_version) == "older"
        ):
            raise FlashError(
                f"downgrade of application {info.appl_version} -> {appl.version} "
                "not allowed"
            )
        if (
            include_fbl
            and fbl is not None
            and not allow_downgrade
            and compare_versions(fbl.version, info.fbl_version) == "older"
        ):
            raise FlashError(
                f"downgrade of bootloader {info.fbl_version} -> {fbl.version} "
                "not allowed"
            )

        if (
            fbl is not None
            and not include_fbl
            and require_matching_fbl
            and info.fbl_version != fbl.version
        ):
            raise BootloaderMismatchError(info.fbl_version, fbl.version)

        # 2. backup of the current parameters (only possible with a running APPL)
        backup_name: str | None = None
        old_values: dict[str, Any] | None = None
        old_layout: str | None = None
        if info.app_state == 3:
            manager.update_progress(0, "backup")
            backup_name, old_values, old_layout = await _backup_device_values(
                hass, entry, session, device, "before_flash"
            )

        # 4. download
        active = client
        if include_fbl and fbl is not None:
            active = await download_part(
                active,
                address=ADDR_FBL,
                data=fbl_data,
                compressed=fbl_lzss,
                progress=manager.update_progress,
                is_master=is_master,
                reconnect=_reconnect,
                verify_address=ADDR_FBL,
                finalize="fbl_patch",
                progress_range=PROGRESS_FBL,
                stage="fbl",
            )
            state_ok = (await read_ecu_info(active)).fbl_version == fbl.version
            if not state_ok:
                raise FlashError("bootloader version mismatch after update")
        await download_part(
            active,
            address=ADDR_APPL,
            data=appl_data,
            compressed=appl_lzss,
            progress=manager.update_progress,
            is_master=is_master,
            reconnect=_reconnect,
            verify_address=ADDR_APPL,
            finalize="reset",
            progress_range=PROGRESS_APPL_AFTER_FBL
            if include_fbl
            else PROGRESS_APPL_ONLY,
            stage="appl",
        )

        # 5. verify the installed versions
        manager.update_progress(PROGRESS_PARAMS[0], "verify_versions")
        client = await _wait_for_application(session, device)
        new_info = await read_ecu_info(client)
        if new_info.appl_version != appl.version:
            raise FlashError(
                f"application version mismatch after flash: {new_info.appl_version} "
                f"!= {appl.version}"
            )
        if include_fbl and fbl is not None and new_info.fbl_version != fbl.version:
            raise FlashError(
                f"bootloader version mismatch after flash: {new_info.fbl_version} "
                f"!= {fbl.version}"
            )

        # 6. parameters
        result: dict[str, Any] = {
            "ok": True,
            "appl_version": new_info.appl_version,
            "fbl_version": new_info.fbl_version,
            "params": "unchanged",
            "backup": backup_name,
            "accepted": True,
            "warnings": [],
        }
        block = await _read_device_block(hass, client, device)
        stored = f"{block.layout_hash:08x}"
        rejected, read_failed = await _dataset_rejected(client)
        if read_failed:
            result["warnings"].append("dtc_read_failed")
        if new_layout is None:
            result["warnings"].append("target_layout_unknown")
        elif stored != new_layout or rejected:
            if old_values is None or old_layout is None:
                raise FlashError(
                    "parameters must be migrated but no backup values are available"
                )
            manager.update_progress(PROGRESS_PARAMS[0], "params")
            wres = await write_block_in_session(
                hass,
                entry,
                session,
                device,
                old_values,
                source_layout=old_layout,
                backup_reason=None,
                progress_range=PROGRESS_PARAMS,
                stage="params",
            )
            result["params"] = "migrated" if stored != new_layout else "rewritten"
            if "restore_migration" in wres:
                result["migration"] = wres["restore_migration"]
            result["warnings"] += wres.get("warnings", [])
            result["accepted"] = wres.get("accepted", True)
        manager.update_progress(100, "done")
        return result

    is_master = device == 0
    if is_master and coordinator is not None:
        coordinator.diag_paused = True
    try:
        result = await manager.run(
            entry, _job, kind="flash", device=device, extra=job_extra
        )
    finally:
        if coordinator is not None and is_master:
            coordinator.diag_paused = False
            await coordinator.async_request_refresh()
    check_master_plausible(entry, device, result)
    return result


async def async_flash_all_slaves(
    hass: HomeAssistant,
    entry: ConfigEntry,
    filename: str,
    *,
    only_outdated: bool = True,
    use_lzss: bool = True,
) -> dict[str, Any]:
    """Flash the APPL (never the bootloader) of all fan controllers, one by one."""
    if hass.data.get(_BULK_KEY):
        raise DiagBusyError("a bulk update is already running")
    fw: FirmwareFile = await _load(hass, filename)
    if fw.ecu_id != ECU_ID_SLAVE:
        raise FirmwareFileError(
            f"firmware is for ECU {fw.ecu_id} ({fw.ecu_name}), "
            f"fan controllers require ECU {ECU_ID_SLAVE}"
        )
    appl = fw.appl
    if appl is None:
        raise FirmwareFileError("firmware contains no APPL part")
    coordinator = entry.runtime_data
    manager = get_diag_manager(hass)
    fbl_file = fw.parts.get("FBL")
    slaves = []
    for sid in sorted(coordinator.known_slaves):
        s = coordinator.data.slaves.get(sid)
        cached = manager.cached_identification(entry.entry_id, sid)
        slaves.append(
            {
                "id": sid,
                "sw_version": s.sw_version if s else None,
                "comm_timeout": s.comm_timeout if s else True,
                "fbl_version": ((cached or {}).get("info") or {}).get("fbl_version"),
            }
        )
    plan = plan_bulk_targets(
        slaves, appl.version, only_outdated, fbl_file.version if fbl_file else None
    )
    targets = [p["id"] for p in plan if p["action"] == "update"]
    results: dict[str, dict[str, Any]] = {
        str(p["id"]): {
            "status": "skipped",
            "reason": p["reason"],
            "installed": p["installed"],
            "fbl_version": p["fbl_version"],
        }
        for p in plan
        if p["action"] == "skip"
    }
    hass.data[_BULK_KEY] = True
    try:
        for index, device in enumerate(targets, start=1):
            extra = {
                "bulk": {
                    "index": index,
                    "total": len(targets),
                    "device": device,
                    "name": slave_name(coordinator.data.master, device),
                }
            }
            try:
                res = await async_flash(
                    hass,
                    entry,
                    device,
                    filename,
                    include_fbl=False,
                    allow_downgrade=False,
                    use_lzss=use_lzss,
                    job_extra=extra,
                    require_matching_fbl=True,
                )
            except BootloaderMismatchError as err:
                _LOGGER.info(
                    "Bulk update of fan controller %s skipped: %s", device, err
                )
                results[str(device)] = {
                    "status": "skipped",
                    "reason": "bootloader_differs",
                    "installed": coordinator.data.slaves[device].sw_version
                    if device in coordinator.data.slaves
                    else None,
                    "fbl_version": err.installed,
                }
            except (DiagError, FirmwareFileError, TimeoutError) as err:
                _LOGGER.warning(
                    "Bulk update of fan controller %s failed: %s", device, err
                )
                results[str(device)] = {
                    "status": "error",
                    "error": f"{type(err).__name__}: {err}",
                }
                if isinstance(err, DiagBusyError) and index == 1:
                    raise
            else:
                results[str(device)] = {
                    "status": "ok",
                    "appl_version": res.get("appl_version"),
                    "params": res.get("params"),
                    "accepted": res.get("accepted", True),
                    "warnings": res.get("warnings", []),
                    "backup": res.get("backup"),
                }
    finally:
        hass.data.pop(_BULK_KEY, None)
    await coordinator.async_request_refresh()
    return {
        "appl_version": appl.version,
        "results": dict(sorted(results.items(), key=lambda kv: int(kv[0]))),
    }
