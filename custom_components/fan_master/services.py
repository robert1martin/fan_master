"""Services of the Fan Master integration."""

import dataclasses
import json
import logging
from pathlib import Path
from typing import Any

import probatio
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import CONF_HOST
from homeassistant.core import (
    HomeAssistant,
    ServiceCall,
    ServiceResponse,
    SupportsResponse,
    callback,
)
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import config_validation as cv

from .const import CONF_DIAG_PORT, DEFAULT_DIAG_PORT, DOMAIN
from .diag import (
    DiagBusyError,
    DiagError,
    DiagSession,
    UdsError,
    read_ecu_info,
)
from .diag.params import PARAM_ADDRESS, ParamBlockError, ParamSchema, read_param_block

_LOGGER = logging.getLogger(__name__)

SERVICE_DIAGNOSTIC_PROBE = "diagnostic_probe"
ATTR_CONFIG_ENTRY_ID = "config_entry_id"
ATTR_SLAVES = "slaves"
ATTR_READ_DTCS = "read_dtcs"
ATTR_DEVICE = "device"
SERVICE_READ_PARAMETERS = "read_parameters"

PARAMCFG_DIR = Path(__file__).parent / "paramcfg"
LAYOUT_HASH_OFFSET = 4
PARAM_HEADER_SIZE = 8

# Master only: supply and RTC battery voltage (raw u16 big endian)
MASTER_EXTRA_DIDS = {"supply_voltage_raw": 0x0014, "rtc_battery_raw": 0x0050}

PROBE_SCHEMA = probatio.Schema(
    {
        probatio.Required(ATTR_CONFIG_ENTRY_ID): cv.string,
        probatio.Optional(ATTR_SLAVES): [
            probatio.All(probatio.Coerce(int), probatio.Range(min=1, max=30))
        ],
        probatio.Optional(ATTR_READ_DTCS, default=False): probatio.Coerce(bool),
    }
)

READ_PARAMS_SCHEMA = probatio.Schema(
    {
        probatio.Required(ATTR_CONFIG_ENTRY_ID): cv.string,
        probatio.Optional(ATTR_DEVICE, default=0): probatio.All(
            probatio.Coerce(int), probatio.Range(min=0, max=30)
        ),
    }
)


def _load_schema(device_id: int, layout_hash: int) -> ParamSchema | None:
    """Load the bundled parameter config matching device id and layout hash."""
    path = PARAMCFG_DIR / f"ecu{device_id}_{layout_hash:08x}.json"
    if not path.is_file():
        return None
    return ParamSchema.from_config(json.loads(path.read_text(encoding="utf-8")))


def _json_value(value: Any) -> Any:
    return round(value, 6) if isinstance(value, float) else value


def _info_dict(info: Any) -> dict[str, Any]:
    data = dataclasses.asdict(info)
    data["app_state_name"] = info.app_state_name
    if data.get("appl_build") is not None:
        data["appl_build"] = data["appl_build"].isoformat()
    return data


async def _probe_ecu(session: DiagSession, subsystem_id: int, read_dtcs: bool) -> dict:
    """Read identification (and optionally DTCs) of one ECU, never raising."""
    client = session.client(subsystem_id)
    result: dict[str, Any] = {}
    try:
        result.update(_info_dict(await read_ecu_info(client)))
        if subsystem_id == 0:
            for key, did in MASTER_EXTRA_DIDS.items():
                try:
                    raw = await client.read_did(did)
                except UdsError as err:
                    result[key] = f"error: {err}"
                else:
                    result[key] = raw.hex(" ")
        if read_dtcs:
            result["dtcs"] = [
                {"dtc": f"{dtc:06X}", "status": f"{status:02X}"}
                for dtc, status in await client.read_dtcs()
            ]
    except (DiagError, TimeoutError) as err:
        result["error"] = f"{type(err).__name__}: {err}"
    return result


async def _async_diagnostic_probe(call: ServiceCall) -> ServiceResponse:
    """Read-only diagnostic probe of the master and selected slaves."""
    hass = call.hass
    entry = hass.config_entries.async_get_entry(call.data[ATTR_CONFIG_ENTRY_ID])
    if entry is None or entry.domain != DOMAIN:
        raise ServiceValidationError(
            translation_domain=DOMAIN, translation_key="invalid_config_entry"
        )

    slaves: list[int] | None = call.data.get(ATTR_SLAVES)
    if slaves is None:
        slaves = (
            sorted(entry.runtime_data.known_slaves)
            if entry.state is ConfigEntryState.LOADED
            else []
        )

    host = entry.data[CONF_HOST]
    port = entry.options.get(CONF_DIAG_PORT, DEFAULT_DIAG_PORT)
    read_dtcs = call.data[ATTR_READ_DTCS]
    try:
        async with DiagSession(host, port) as session:
            response: dict[str, Any] = {
                "host": host,
                "port": port,
                "master": await _probe_ecu(session, 0, read_dtcs),
                "slaves": {
                    str(slave_id): await _probe_ecu(session, slave_id, read_dtcs)
                    for slave_id in slaves
                },
            }
    except DiagBusyError as err:
        raise HomeAssistantError(
            translation_domain=DOMAIN, translation_key="diag_port_busy"
        ) from err
    except DiagError as err:
        raise HomeAssistantError(
            translation_domain=DOMAIN,
            translation_key="diag_failed",
            translation_placeholders={"error": str(err)},
        ) from err
    _LOGGER.debug("Diagnostic probe result: %s", response)
    return response


def _get_entry(hass: HomeAssistant, entry_id: str) -> Any:
    entry = hass.config_entries.async_get_entry(entry_id)
    if entry is None or entry.domain != DOMAIN:
        raise ServiceValidationError(
            translation_domain=DOMAIN, translation_key="invalid_config_entry"
        )
    return entry


async def _async_read_parameters(call: ServiceCall) -> ServiceResponse:
    """Read the stored parameter block of the master (device 0) or a slave."""
    hass = call.hass
    entry = _get_entry(hass, call.data[ATTR_CONFIG_ENTRY_ID])
    subsystem_id: int = call.data[ATTR_DEVICE]
    host = entry.data[CONF_HOST]
    port = entry.options.get(CONF_DIAG_PORT, DEFAULT_DIAG_PORT)
    try:
        async with DiagSession(host, port) as session:
            client = session.client(subsystem_id)
            info = await read_ecu_info(client)
            if info.device_id not in PARAM_ADDRESS:
                raise HomeAssistantError(
                    translation_domain=DOMAIN,
                    translation_key="diag_failed",
                    translation_placeholders={
                        "error": f"unknown device id {info.device_id}"
                    },
                )
            address = PARAM_ADDRESS[info.device_id]
            header = await read_param_block(client, address, PARAM_HEADER_SIZE)
            layout_hash = int.from_bytes(
                header[LAYOUT_HASH_OFFSET : LAYOUT_HASH_OFFSET + 4], "little"
            )
            schema = await hass.async_add_executor_job(
                _load_schema, info.device_id, layout_hash
            )
            raw = await read_param_block(
                client, address, schema.block_size if schema else 64
            )
    except DiagBusyError as err:
        raise HomeAssistantError(
            translation_domain=DOMAIN, translation_key="diag_port_busy"
        ) from err
    except DiagError as err:
        raise HomeAssistantError(
            translation_domain=DOMAIN,
            translation_key="diag_failed",
            translation_placeholders={"error": str(err)},
        ) from err

    response: dict[str, Any] = {
        "device": subsystem_id,
        "device_id": info.device_id,
        "appl_version": info.appl_version,
        "layout_hash": f"{layout_hash:08x}",
        "header_raw": raw[:8].hex(" "),
    }
    if schema is None:
        response["error"] = "no bundled parameter description for this layout hash"
        response["raw_head"] = raw[:64].hex(" ")
        return response
    try:
        values = schema.parse_block(raw)
        response["valid"] = True
    except ParamBlockError as err:
        response["valid"] = False
        response["validation_error"] = str(err)
        values = schema.parse_block(raw, verify=False)
    defaults = schema.defaults()
    response["parameters"] = {k: _json_value(v) for k, v in values.items()}
    response["changed_from_default"] = sorted(
        k
        for k, v in values.items()
        if not (
            abs(v - defaults[k]) < 1e-3
            if isinstance(v, float) and isinstance(defaults[k], (int, float))
            else v == defaults[k]
        )
    )
    return response


@callback
def async_setup_services(hass: HomeAssistant) -> None:
    """Register the integration services."""
    hass.services.async_register(
        DOMAIN,
        SERVICE_DIAGNOSTIC_PROBE,
        _async_diagnostic_probe,
        schema=PROBE_SCHEMA,
        supports_response=SupportsResponse.ONLY,
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_READ_PARAMETERS,
        _async_read_parameters,
        schema=READ_PARAMS_SCHEMA,
        supports_response=SupportsResponse.ONLY,
    )
