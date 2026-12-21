"""Services of the Fan Master integration."""

import dataclasses
import logging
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

_LOGGER = logging.getLogger(__name__)

SERVICE_DIAGNOSTIC_PROBE = "diagnostic_probe"
ATTR_CONFIG_ENTRY_ID = "config_entry_id"
ATTR_SLAVES = "slaves"
ATTR_READ_DTCS = "read_dtcs"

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
