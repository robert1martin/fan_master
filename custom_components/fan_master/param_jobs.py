"""Parameter read / write / backup jobs for the Fan Master panel."""

from __future__ import annotations

import asyncio
import json
import logging
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .const import expected_ecu_id
from .diag import DiagError, DiagSession, UdsClient, read_ecu_info
from .diag.flasher import FlashError, download_part, read_app_state
from .diag.params import (
    PARAM_ADDRESS,
    MigrationReport,
    ParamBlockError,
    ParamDef,
    ParamSchema,
    ParamValueError,
    effective_value,
    migrate_values,
    read_param_block,
)
from .diag_manager import get_diag_manager

_LOGGER = logging.getLogger(__name__)

PARAMCFG_DIR = Path(__file__).parent / "paramcfg"
USER_PARAMCFG_NAME = ("fan_master", "paramcfg")
INDEX_NAME = "index.json"
DTC_DATASET_UNPLAUSIBLE = 0x000004
DTC_TEST_FAILED = 0x01
LAYOUT_HASH_OFFSET = 4
PARAM_HEADER_SIZE = 8
BACKUP_DIR_NAME = ("fan_master", "backups")
APPL_WAIT_TIMEOUT = 20.0

_INT_RANGE = {
    "uint8_t": (0, 0xFF),
    "int8_t": (-0x80, 0x7F),
    "uint16_t": (0, 0xFFFF),
    "int16_t": (-0x8000, 0x7FFF),
    "uint32_t": (0, 0xFFFFFFFF),
    "int32_t": (-0x80000000, 0x7FFFFFFF),
}


# Last read schema per (entry_id, device) for server-side checks without device I/O.
_SCHEMA_CACHE: dict[tuple[str, int], ParamSchema] = {}


def _user_dir(hass: HomeAssistant) -> Path:
    return Path(hass.config.path(*USER_PARAMCFG_NAME))


_INDEX_CACHE: dict[tuple[Any, ...], dict[str, dict[str, str]]] = {}


def _mtime(path: Path) -> float | None:
    try:
        return path.stat().st_mtime
    except OSError:
        return None


def _read_index(path: Path) -> dict[str, dict[str, str]]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    versions = data.get("versions") if isinstance(data, dict) else None
    if not isinstance(versions, dict):
        return {}
    return {
        str(dev): {str(v): str(h).lower() for v, h in vers.items()}
        for dev, vers in versions.items()
        if isinstance(vers, dict)
    }


def _load_index(user_dir: Path | None = None) -> dict[str, dict[str, str]]:
    """Bundled index merged with the user index (user entries win); cached by mtime."""
    bundled = PARAMCFG_DIR / INDEX_NAME
    user = user_dir / INDEX_NAME if user_dir else None
    key = (_mtime(bundled), str(user), _mtime(user) if user else None)
    if (cached := _INDEX_CACHE.get(key)) is not None:
        return cached
    merged = _read_index(bundled)
    if user is not None:
        for dev, vers in _read_index(user).items():
            merged.setdefault(dev, {}).update(vers)
    _INDEX_CACHE.clear()
    _INDEX_CACHE[key] = merged
    return merged


def _load_schema(
    device_id: int, layout_hash: int, user_dir: Path | None = None
) -> ParamSchema | None:
    """Load the parameter config for device id and layout hash (user dir first)."""
    name = f"ecu{device_id}_{layout_hash:08x}.json"
    for directory in (user_dir, PARAMCFG_DIR):
        if directory is None:
            continue
        path = directory / name
        if path.is_file():
            return ParamSchema.from_config(json.loads(path.read_text(encoding="utf-8")))
    return None


async def target_layout(
    hass: HomeAssistant, device_id: int, appl_version: str | None
) -> str | None:
    """Layout hash (8 hex digits) the installed software expects, if known."""
    if not appl_version:
        return None
    index = await hass.async_add_executor_job(_load_index, _user_dir(hass))
    return index.get(str(device_id), {}).get(appl_version)


def _register_param_config(
    user_dir: Path, device_id: int, appl_version: str, cfg: dict[str, Any]
) -> str:
    schema = ParamSchema.from_config(cfg)
    layout = schema.block_config["LayoutHash"]["value"]
    user_dir.mkdir(parents=True, exist_ok=True)
    (user_dir / f"ecu{device_id}_{layout:08x}.json").write_text(
        json.dumps(cfg), encoding="utf-8"
    )
    index_path = user_dir / INDEX_NAME
    index = _read_index(index_path)
    index.setdefault(str(device_id), {})[appl_version] = f"{layout:08x}"
    index_path.write_text(
        json.dumps({"versions": index}, indent=2, sort_keys=True), encoding="utf-8"
    )
    return f"{layout:08x}"


async def register_param_config(
    hass: HomeAssistant, device_id: int, appl_version: str, cfg: dict[str, Any]
) -> str:
    """Store a parameter config in the user dir and map ``appl_version`` to it."""
    return await hass.async_add_executor_job(
        _register_param_config, _user_dir(hass), device_id, appl_version, cfg
    )


def _json_value(value: Any) -> Any:
    return round(value, 6) if isinstance(value, float) else value


def _schema_entry(p: ParamDef) -> dict[str, Any]:
    name = p.name.removeprefix("Param.")
    group, _, label = name.rpartition(".")
    entry: dict[str, Any] = {
        "name": p.name,
        "group": group,
        "label": label,
        "unit": p.unit,
        "doc": p.doc,
        "scaling": p.scaling,
        "default": _json_value(p.default),
        "size": p.size,
        "raw_type": p.type,
        "scaling_offset": p.scaling_offset,
        "int": p.type in _INT_RANGE,
    }
    if p.type == "bool":
        entry["type"] = "bool"
    elif (n := p.char_size) is not None:
        entry["type"] = "string"
        entry["maxlen"] = n - 1
    else:
        entry["type"] = "number"
        lo, hi = _INT_RANGE.get(p.type, (None, None))
        if p.scaling is not None and lo is not None and hi is not None:
            lo, hi = lo * p.scaling, hi * p.scaling
            lo += p.scaling_offset or 0
            hi += p.scaling_offset or 0
        entry["min"] = p.min if p.min is not None else lo
        entry["max"] = p.max if p.max is not None else hi
        if p.type == "float":
            entry["step"] = 0.01
        elif p.scaling is not None:
            entry["step"] = p.scaling
        else:
            entry["step"] = 1
    return entry


class _DeviceBlock:
    """Identification + raw parameter block of one device."""

    def __init__(
        self,
        device_id: int,
        appl_version: str | None,
        layout_hash: int,
        schema: ParamSchema | None,
        raw: bytes,
    ) -> None:
        self.device_id = device_id
        self.appl_version = appl_version
        self.layout_hash = layout_hash
        self.schema = schema
        self.raw = raw


async def _read_device_block(
    hass: HomeAssistant, client: UdsClient, device: int
) -> _DeviceBlock:
    info = await read_ecu_info(client)
    if info.device_id not in PARAM_ADDRESS:
        raise FlashError(f"unknown device id {info.device_id}")
    if info.device_id != expected_ecu_id(device):
        raise FlashError(
            f"device {device} reports ECU id {info.device_id}, "
            f"expected {expected_ecu_id(device)}"
        )
    address = PARAM_ADDRESS[info.device_id]
    header = await read_param_block(client, address, PARAM_HEADER_SIZE)
    layout_hash = int.from_bytes(
        header[LAYOUT_HASH_OFFSET : LAYOUT_HASH_OFFSET + 4], "little"
    )
    schema = await hass.async_add_executor_job(
        _load_schema, info.device_id, layout_hash, _user_dir(hass)
    )
    raw = await read_param_block(client, address, schema.block_size if schema else 64)
    return _DeviceBlock(info.device_id, info.appl_version, layout_hash, schema, raw)


def _parse(block: _DeviceBlock) -> tuple[dict[str, Any], bool, str | None]:
    assert block.schema is not None
    try:
        return block.schema.parse_block(block.raw), True, None
    except ParamBlockError as err:
        return block.schema.parse_block(block.raw, verify=False), False, str(err)


@dataclass
class _Plan:
    """Stored vs. target layout of a device and the values in the target layout."""

    stored_hash: str
    target_hash: str | None
    schema: ParamSchema | None  # editor schema: target if known, else stored
    target_schema: ParamSchema | None
    values: dict[str, Any] | None
    valid: bool
    error: str | None
    report: MigrationReport | None
    stored_unreadable: bool

    @property
    def layout_match(self) -> bool:
        return self.target_hash is not None and self.target_hash == self.stored_hash


async def _plan(hass: HomeAssistant, block: _DeviceBlock) -> _Plan:
    stored_hash = f"{block.layout_hash:08x}"
    target_hash = await target_layout(hass, block.device_id, block.appl_version)
    target_schema: ParamSchema | None = None
    if target_hash is not None:
        try:
            target_schema = await hass.async_add_executor_job(
                _load_schema, block.device_id, int(target_hash, 16), _user_dir(hass)
            )
        except ValueError:
            target_schema = None
        if target_schema is None:
            _LOGGER.warning(
                "Layout %s of device %s is not available", target_hash, block.device_id
            )
            target_hash = None
    stored_values: dict[str, Any] | None = None
    valid, err = True, None
    if block.schema is not None:
        stored_values, valid, err = _parse(block)
    else:
        valid, err = False, "unknown stored layout"
    report: MigrationReport | None = None
    unreadable = False
    schema = block.schema
    values = stored_values
    if target_schema is not None:
        schema = target_schema
        if target_hash != stored_hash:
            if block.schema is not None and stored_values is not None:
                report = migrate_values(block.schema, stored_values, target_schema)
            else:
                unreadable = True
                report = MigrationReport(
                    values=target_schema.defaults(),
                    new_defaults=[p.name for p in target_schema.parameters],
                )
            values = report.values
    return _Plan(
        stored_hash,
        target_hash,
        schema,
        target_schema,
        values,
        valid,
        err,
        report,
        unreadable,
    )


async def async_read_params(
    hass: HomeAssistant, entry: ConfigEntry, device: int
) -> dict[str, Any]:
    """Read the parameter block and return values + schema for the panel."""

    async def _job(session: DiagSession) -> dict[str, Any]:
        block = await _read_device_block(hass, session.client(device), device)
        plan = await _plan(hass, block)
        result: dict[str, Any] = {
            "device": device,
            "device_id": block.device_id,
            "appl_version": block.appl_version,
            "layout_hash": plan.stored_hash,
            "stored_layout": plan.stored_hash,
            "target_layout": plan.target_hash,
            "layout_match": plan.layout_match,
            "writable": plan.target_schema is not None,
        }
        if plan.target_schema is None:
            result["write_blocked_reason"] = "unknown_software"
        if plan.schema is None or plan.values is None:
            raise FlashError(
                f"no parameter description for layout {plan.stored_hash} "
                f"(software {block.appl_version})"
            )
        _SCHEMA_CACHE[(entry.entry_id, device)] = plan.schema
        result["valid"] = plan.valid
        if plan.error and block.schema is not None:
            result["validation_error"] = plan.error
        if plan.report is not None:
            result["migration"] = plan.report.to_dict()
            if plan.stored_unreadable:
                result["stored_unreadable"] = True
        result["values"] = {k: _json_value(v) for k, v in plan.values.items()}
        result["schema"] = [_schema_entry(p) for p in plan.schema.parameters]
        return result

    return await get_diag_manager(hass).run(
        entry, _job, kind="params_read", device=device
    )


# -- backups -------------------------------------------------------------------
def _backup_dir(hass: HomeAssistant) -> Path:
    return Path(hass.config.path(*BACKUP_DIR_NAME))


def _prefix(entry: ConfigEntry, device: int) -> str:
    return f"{entry.unique_id or entry.entry_id}_dev{device}_"


def _write_backup(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def _backup_payload(
    entry: ConfigEntry,
    device: int,
    block: _DeviceBlock,
    values: dict[str, Any],
    stamp: datetime,
    reason: str,
    target_hash: str | None = None,
) -> dict[str, Any]:
    return {
        "timestamp": stamp.isoformat(timespec="seconds"),
        "entry_id": entry.entry_id,
        "device": device,
        "device_id": block.device_id,
        "appl_version": block.appl_version,
        "layout_hash": f"{block.layout_hash:08x}",
        "stored_layout": f"{block.layout_hash:08x}",
        "target_layout": target_hash,
        "reason": reason,
        "values": {k: _json_value(v) for k, v in values.items()},
        "raw_hex": block.raw.hex(),
    }


async def _save_backup(
    hass: HomeAssistant,
    entry: ConfigEntry,
    device: int,
    block: _DeviceBlock,
    values: dict[str, Any],
    reason: str,
    target_hash: str | None = None,
) -> str:
    stamp = datetime.now()  # noqa: DTZ005
    filename = f"{_prefix(entry, device)}{stamp:%Y%m%d_%H%M%S}.json"
    payload = _backup_payload(entry, device, block, values, stamp, reason, target_hash)
    await hass.async_add_executor_job(
        _write_backup, _backup_dir(hass) / filename, payload
    )
    return filename


def _list_backups(directory: Path, prefix: str) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    if not directory.is_dir():
        return out
    for path in sorted(directory.glob(f"{prefix}*.json"), reverse=True):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        out.append(
            {
                "filename": path.name,
                "timestamp": data.get("timestamp"),
                "appl_version": data.get("appl_version"),
                "reason": data.get("reason") or "before_write",
            }
        )
    return out


async def async_list_backups(
    hass: HomeAssistant, entry: ConfigEntry, device: int
) -> list[dict[str, Any]]:
    """List stored parameter backups of a device (newest first)."""
    return await hass.async_add_executor_job(
        _list_backups, _backup_dir(hass), _prefix(entry, device)
    )


def _load_backup(directory: Path, prefix: str, filename: str) -> dict[str, Any]:
    if (
        Path(filename).name != filename
        or not filename.endswith(".json")
        or not filename.startswith(prefix)
    ):
        raise FlashError("invalid backup filename")
    path = directory / filename
    if not path.is_file():
        raise FlashError("backup not found")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as err:
        raise FlashError(f"cannot read backup: {err}") from err


async def async_restore_backup(
    hass: HomeAssistant, entry: ConfigEntry, device: int, filename: str
) -> dict[str, Any]:
    """Write all values of a backup back to the device (migrated if needed)."""
    data = await hass.async_add_executor_job(
        _load_backup, _backup_dir(hass), _prefix(entry, device), filename
    )
    values = data.get("values")
    if not isinstance(values, dict):
        raise FlashError("backup contains no values")
    source = data.get("stored_layout") or data.get("layout_hash")
    return await async_write_params(
        hass, entry, device, values, source_layout=str(source) if source else None
    )


# -- write -----------------------------------------------------------------------
async def _wait_for_application(session: DiagSession, device: int) -> UdsClient:
    """Wait until the ECU runs the application again (reconnect for the master)."""
    deadline = time.monotonic() + APPL_WAIT_TIMEOUT
    client = session.client(device)
    last: Exception | None = None
    while time.monotonic() < deadline:
        try:
            if not session.transport.connected:
                if device != 0:
                    raise FlashError("diagnostic connection lost")
                client = await session.reconnect(attempts=3)
            if await read_app_state(client) == 3:
                return client
        except FlashError:
            raise
        except (DiagError, TimeoutError) as err:
            last = err
            _LOGGER.debug("Waiting for application: %s", err)
            if device == 0 and session.transport.connected:
                try:
                    client = await session.reconnect(attempts=3)
                except DiagError as rerr:
                    last = rerr
        await asyncio.sleep(1.0)
    raise FlashError(f"ECU did not return to application: {last}")


async def _dataset_rejected(client: UdsClient) -> tuple[bool, bool]:
    """(rejected, read_failed): DTC 0x000004 active in the device?"""
    try:
        dtcs = await client.read_dtcs()
    except (DiagError, TimeoutError) as err:
        _LOGGER.warning("Cannot read DTCs after parameter write: %s", err)
        return False, True
    rejected = any(
        code & 0xFFFFFF == DTC_DATASET_UNPLAUSIBLE and status & DTC_TEST_FAILED
        for code, status in dtcs
    )
    return rejected, False


async def write_block_in_session(
    hass: HomeAssistant,
    entry: ConfigEntry,
    session: DiagSession,
    device: int,
    changes: dict[str, Any],
    *,
    source_layout: str | None = None,
    backup_reason: str | None = "before_write",
    progress_range: tuple[float, float] = (0.0, 100.0),
    stage: str | None = None,
) -> dict[str, Any]:
    """Merge ``changes`` into the device parameters and download them.

    Runs inside an already open diagnostic session (no new DiagManager job).
    The block is always built with the layout the installed software expects.
    ``source_layout`` is the layout ``changes`` are expressed in; they are
    migrated to the target layout first when it differs. ``backup_reason=None``
    skips the pre-write backup.
    """
    manager = get_diag_manager(hass)
    client = session.client(device)
    lo, hi = progress_range
    manager.update_progress(lo, "params_read" if stage else "Read")
    block = await _read_device_block(hass, client, device)
    plan = await _plan(hass, block)
    schema = plan.target_schema
    if schema is None or plan.target_hash is None:
        raise ParamValueError(
            f"Software {block.appl_version} unknown - upload firmware file"
        )
    _SCHEMA_CACHE[(entry.entry_id, device)] = schema
    if not plan.valid and block.schema is not None:
        _LOGGER.warning("Parameter block of device %s invalid, rewriting", device)
    base = dict(plan.values or schema.defaults())
    migration = plan.report
    eff_changes = dict(changes)
    restore_report: MigrationReport | None = None
    if source_layout and source_layout.lower() != plan.target_hash:
        src = await hass.async_add_executor_job(
            _load_schema, block.device_id, int(source_layout, 16), _user_dir(hass)
        )
        if src is None:
            raise FlashError(f"unknown backup layout {source_layout}")
        restore_report = migrate_values(src, changes, schema)
        eff_changes = restore_report.values
    merged = {**base, **eff_changes}
    new_block = schema.build_block(merged)  # ParamValueError before any download
    written: dict[str, Any] = {}
    for name, value in eff_changes.items():
        if (pdef := schema.param(name)) is not None:
            written[name] = _json_value(effective_value(pdef, value))

    filename: str | None = None
    if backup_reason is not None:
        stored_values = _parse(block)[0] if block.schema is not None else {}
        filename = await _save_backup(
            hass, entry, device, block, stored_values, backup_reason, plan.target_hash
        )

    async def _reconnect() -> UdsClient:
        return await session.reconnect()

    await download_part(
        client,
        address=PARAM_ADDRESS[block.device_id],
        data=new_block,
        progress=manager.update_progress,
        is_master=device == 0,
        reconnect=_reconnect,
        progress_range=progress_range,
        stage=stage,
    )

    manager.update_progress(hi, "verify" if stage else "Verify")
    client = await _wait_for_application(session, device)
    readback = await read_param_block(
        client, PARAM_ADDRESS[block.device_id], len(new_block)
    )
    if readback != new_block:
        raise FlashError("verify mismatch")
    warnings: list[str] = []
    rejected, read_failed = await _dataset_rejected(client)
    if read_failed:
        warnings.append("dtc_read_failed")
    if rejected:
        raise FlashError("device rejected parameter block (dataset unplausible)")
    result: dict[str, Any] = {
        "ok": True,
        "accepted": True,
        "backup": filename,
        "written": written,
        "target_layout": plan.target_hash,
        "stored_layout": plan.stored_hash,
        "warnings": warnings,
    }
    if migration is not None:
        result["migration"] = migration.to_dict()
    if restore_report is not None:
        result["restore_migration"] = restore_report.to_dict()
    return result


def check_master_plausible(
    entry: ConfigEntry, device: int, result: dict[str, Any]
) -> None:
    """Add the coordinator's dataset plausibility of the master to ``result``."""
    coordinator = getattr(entry, "runtime_data", None)
    if device != 0 or coordinator is None:
        return
    data = getattr(coordinator, "data", None)
    if data is None:
        return
    plausible = bool(data.master.dataset_plausible)
    result["master_dataset_plausible"] = plausible
    if not plausible:
        result["accepted"] = False
        result.setdefault("warnings", []).append("master_dataset_not_plausible")


async def async_write_params(
    hass: HomeAssistant,
    entry: ConfigEntry,
    device: int,
    changes: dict[str, Any],
    *,
    source_layout: str | None = None,
) -> dict[str, Any]:
    """Merge ``changes`` into the device parameters and download them.

    The block is always built with the layout the installed software expects.
    ``source_layout`` is the layout ``changes`` are expressed in (restore of a
    backup); they are migrated to the target layout first when it differs.
    """
    manager = get_diag_manager(hass)
    coordinator = getattr(entry, "runtime_data", None)

    async def _job(session: DiagSession) -> dict[str, Any]:
        return await write_block_in_session(
            hass, entry, session, device, changes, source_layout=source_layout
        )

    if device == 0 and coordinator is not None:
        coordinator.diag_paused = True
    try:
        result = await manager.run(entry, _job, kind="params_write", device=device)
    finally:
        if coordinator is not None:
            coordinator.diag_paused = False
            await coordinator.async_request_refresh()
    check_master_plausible(entry, device, result)
    return result


# -- check / backup jobs ---------------------------------------------------------
def check_params(
    entry: ConfigEntry, device: int, changes: dict[str, Any]
) -> dict[str, Any]:
    """Validate ``changes`` against the cached schema without touching the device."""
    schema = _SCHEMA_CACHE.get((entry.entry_id, device))
    if schema is None:
        raise KeyError("read parameters first")
    errors: dict[str, str] = {}
    effective: dict[str, Any] = {}
    for name, value in changes.items():
        pdef = schema.param(name)
        if pdef is None:
            errors[name] = "unknown parameter"
            continue
        try:
            effective[name] = _json_value(effective_value(pdef, value))
        except ParamValueError as err:
            errors[name] = str(err)
    return {"valid": not errors, "errors": errors, "effective": effective}


async def _backup_device(
    hass: HomeAssistant,
    entry: ConfigEntry,
    session: DiagSession,
    device: int,
    reason: str,
) -> str:
    block = await _read_device_block(hass, session.client(device), device)
    if block.schema is None:
        raise FlashError(
            f"no bundled parameter description for layout {block.layout_hash:08x}"
        )
    target = await target_layout(hass, block.device_id, block.appl_version)
    values, _, _ = _parse(block)
    return await _save_backup(hass, entry, device, block, values, reason, target)


async def _backup_device_values(
    hass: HomeAssistant,
    entry: ConfigEntry,
    session: DiagSession,
    device: int,
    reason: str,
) -> tuple[str, dict[str, Any], str]:
    """Back up the device block; returns (filename, values, stored layout hash)."""
    block = await _read_device_block(hass, session.client(device), device)
    if block.schema is None:
        raise FlashError(
            f"no parameter description for layout {block.layout_hash:08x}; "
            "cannot back up parameters"
        )
    target = await target_layout(hass, block.device_id, block.appl_version)
    values, _, _ = _parse(block)
    name = await _save_backup(hass, entry, device, block, values, reason, target)
    return name, values, f"{block.layout_hash:08x}"


async def async_backup_params(
    hass: HomeAssistant, entry: ConfigEntry, device: int
) -> dict[str, Any]:
    """Read the parameter block and store it as manual backup (no write)."""

    async def _job(session: DiagSession) -> dict[str, Any]:
        name = await _backup_device(hass, entry, session, device, "manual")
        return {"filename": name}

    return await get_diag_manager(hass).run(
        entry, _job, kind="params_backup", device=device
    )


async def async_backup_all(hass: HomeAssistant, entry: ConfigEntry) -> dict[str, Any]:
    """Back up master and all known slaves in one session; continue on errors."""
    manager = get_diag_manager(hass)
    coordinator = entry.runtime_data
    devices = [0, *sorted(coordinator.known_slaves)]

    async def _job(session: DiagSession) -> dict[str, Any]:
        results: dict[str, Any] = {}
        for idx, device in enumerate(devices, 1):
            manager.update_progress(
                100 * (idx - 1) / len(devices), f"Device {idx}/{len(devices)}"
            )
            try:
                name = await _backup_device(hass, entry, session, device, "manual")
                results[str(device)] = {"ok": True, "filename": name}
            except (DiagError, FlashError, ParamBlockError, TimeoutError) as err:
                results[str(device)] = {
                    "ok": False,
                    "error": f"{type(err).__name__}: {err}",
                }
        manager.update_progress(100, f"Device {len(devices)}/{len(devices)}")
        return {"results": results}

    return await manager.run(entry, _job, kind="params_backup_all", device=0)
