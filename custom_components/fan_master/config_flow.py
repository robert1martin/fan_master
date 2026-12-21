"""Config flow for the Fan Master integration."""

import logging
import re
from typing import Any

import probatio
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.const import CONF_HOST, CONF_PORT, CONF_SCAN_INTERVAL
from homeassistant.core import callback
from homeassistant.data_entry_flow import section
from homeassistant.helpers import selector
from homeassistant.helpers.service_info.dhcp import DhcpServiceInfo
from homeassistant.util.network import is_host_valid

from .api import FanMasterConnectionError, FanMasterResponseError, async_probe
from .const import (
    CONF_DIAG_PORT,
    CONF_FIRMWARE_SOURCE,
    CONF_FW_BRANCH,
    CONF_FW_PATH,
    CONF_FW_REPOSITORY,
    CONF_FW_TOKEN,
    CONF_FW_URL,
    CONF_FW_USERNAME,
    CONF_MASTER_ID,
    CONF_SERIAL,
    DEFAULT_DIAG_PORT,
    DEFAULT_FW_BRANCH,
    DEFAULT_FW_PATHS,
    DEFAULT_PORT,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    FW_KINDS,
    MAC_PREFIX,
    MAX_SCAN_INTERVAL,
    MIN_SCAN_INTERVAL,
    UNIQUE_ID_PREFIX,
)
from .firmware_source import FirmwareSourceError, GiteaSource, async_test_source

_LOGGER = logging.getLogger(__name__)

PORT_SELECTOR = selector.NumberSelector(
    selector.NumberSelectorConfig(
        min=1, max=65535, step=1, mode=selector.NumberSelectorMode.BOX
    )
)

CONNECTION_SCHEMA = probatio.Schema(
    {
        probatio.Required(CONF_HOST): selector.TextSelector(),
        probatio.Required(CONF_PORT, default=DEFAULT_PORT): PORT_SELECTOR,
    }
)

OPTIONS_SCHEMA = probatio.Schema(
    {
        probatio.Required(
            CONF_SCAN_INTERVAL, default=DEFAULT_SCAN_INTERVAL
        ): selector.NumberSelector(
            selector.NumberSelectorConfig(
                min=MIN_SCAN_INTERVAL,
                max=MAX_SCAN_INTERVAL,
                step=1,
                mode=selector.NumberSelectorMode.BOX,
                unit_of_measurement="s",
            )
        ),
        probatio.Required(CONF_DIAG_PORT, default=DEFAULT_DIAG_PORT): PORT_SELECTOR,
    }
)


def serial_from_mac(mac: str) -> int:
    """Return the device serial number encoded in the last two MAC bytes."""
    digits = mac.replace(":", "").replace("-", "").replace(".", "")
    return int(digits[-4:], 16)


def serial_from_discovery(discovery_info: DhcpServiceInfo) -> int:
    """Return the serial number from the MAC, or from the hostname as fallback."""
    mac = discovery_info.macaddress.replace(":", "").lower()
    if mac.startswith(MAC_PREFIX.lower()):
        return serial_from_mac(mac)
    match = re.search(r"(\d+)$", discovery_info.hostname)
    if match is None:
        raise ValueError("no serial number in discovery data")
    return int(match.group(1))


def unique_id_for_serial(serial: int) -> str:
    """Return the config entry unique id of a device with a known serial."""
    return f"{UNIQUE_ID_PREFIX}{serial}"


def is_serial_unique_id(unique_id: str | None) -> bool:
    """Return True if a unique id was derived from the device serial."""
    return unique_id is not None and unique_id.startswith(UNIQUE_ID_PREFIX)


class FanMasterConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle the config flow for the Fan Master."""

    VERSION = 2

    def __init__(self) -> None:
        """Initialize the flow."""
        self._host: str | None = None
        self._port: int = DEFAULT_PORT
        self._serial: int | None = None
        self._slave_count: int = 0

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlowWithReload:
        """Return the options flow."""
        return FanMasterOptionsFlow()

    async def _async_validate(self, host: str, port: int) -> tuple[int, str | None]:
        """Return (number of coded slaves, error key) for a device."""
        try:
            info = await async_probe(host, port)
        except FanMasterConnectionError:
            _LOGGER.debug("Cannot connect to %s:%s", host, port, exc_info=True)
            return 0, "cannot_connect"
        except FanMasterResponseError:
            _LOGGER.debug("Invalid device at %s:%s", host, port, exc_info=True)
            return 0, "invalid_device"
        except Exception:
            _LOGGER.exception("Unexpected error while connecting to %s:%s", host, port)
            return 0, "unknown"
        return len(info.coded_slaves), None

    async def async_step_dhcp(
        self, discovery_info: DhcpServiceInfo
    ) -> ConfigFlowResult:
        """Handle a device found by DHCP."""
        try:
            serial = serial_from_discovery(discovery_info)
        except ValueError:
            return self.async_abort(reason="not_supported")
        uid = unique_id_for_serial(serial)
        host = discovery_info.ip

        await self.async_set_unique_id(uid)

        if (
            self.hass.config_entries.async_entry_for_domain_unique_id(DOMAIN, uid)
            is None
        ):
            for entry in self._async_current_entries(include_ignore=False):
                # Entries of the old (version 1) integration cannot be migrated;
                # they must not swallow the discovery of the device.
                if entry.version < self.VERSION:
                    continue
                if entry.data.get(CONF_HOST) == host and not is_serial_unique_id(
                    entry.unique_id
                ):
                    return self.async_update_reload_and_abort(
                        entry,
                        unique_id=uid,
                        data_updates={CONF_SERIAL: serial},
                        reason="already_configured",
                    )

        self._abort_if_unique_id_configured(updates={CONF_HOST: host})

        slave_count, error = await self._async_validate(host, DEFAULT_PORT)
        if error is not None:
            return self.async_abort(reason="cannot_connect")

        self._host = host
        self._port = DEFAULT_PORT
        self._serial = serial
        self._slave_count = slave_count
        self.context["title_placeholders"] = {"name": f"Fan Master {serial}"}
        return await self.async_step_discovery_confirm()

    async def async_step_discovery_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Confirm a discovered device."""
        assert self._host is not None
        assert self._serial is not None

        if user_input is not None:
            uid = unique_id_for_serial(self._serial)
            return self.async_create_entry(
                title=f"Fan Master {self._serial}",
                data={
                    CONF_HOST: self._host,
                    CONF_PORT: self._port,
                    CONF_SERIAL: self._serial,
                    CONF_MASTER_ID: uid,
                },
            )

        self._set_confirm_only()
        return self.async_show_form(
            step_id="discovery_confirm",
            description_placeholders={
                "host": self._host,
                "serial": str(self._serial),
                "slaves": str(self._slave_count),
            },
        )

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle manual setup."""
        errors: dict[str, str] = {}
        if user_input is not None:
            host = user_input[CONF_HOST].strip()
            port = int(user_input[CONF_PORT])
            for entry in self._async_current_entries(include_ignore=False):
                if entry.data.get(CONF_HOST) != host:
                    continue
                if entry.version < self.VERSION:
                    return self.async_abort(reason="legacy_entry")
                return self.async_abort(reason="already_configured")
            if not is_host_valid(host):
                errors[CONF_HOST] = "invalid_host"
            else:
                _, error = await self._async_validate(host, port)
                if error is not None:
                    errors["base"] = error
                else:
                    uid = host.lower()
                    await self.async_set_unique_id(uid)
                    self._abort_if_unique_id_configured()
                    return self.async_create_entry(
                        title=f"Fan Master ({host})",
                        data={
                            CONF_HOST: host,
                            CONF_PORT: port,
                            CONF_MASTER_ID: uid,
                        },
                    )

        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(
                CONNECTION_SCHEMA, user_input
            ),
            errors=errors,
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle changing host and port of an existing entry."""
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            host = user_input[CONF_HOST].strip()
            port = int(user_input[CONF_PORT])
            self._async_abort_entries_match({CONF_HOST: host})
            if not is_host_valid(host):
                errors[CONF_HOST] = "invalid_host"
            else:
                _, error = await self._async_validate(host, port)
                if error is not None:
                    errors["base"] = error
                else:
                    unique_id = (
                        entry.unique_id
                        if is_serial_unique_id(entry.unique_id)
                        else host.lower()
                    )
                    title = (
                        entry.title
                        if is_serial_unique_id(entry.unique_id)
                        else f"Fan Master ({host})"
                    )
                    return self.async_update_reload_and_abort(
                        entry,
                        unique_id=unique_id,
                        title=title,
                        data_updates={CONF_HOST: host, CONF_PORT: port},
                    )

        suggested = {CONF_HOST: entry.data[CONF_HOST], CONF_PORT: entry.data[CONF_PORT]}
        if user_input is not None:
            suggested.update(user_input)
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=self.add_suggested_values_to_schema(
                CONNECTION_SCHEMA, suggested
            ),
            errors=errors,
        )


def _source_section_schema(kind: str) -> probatio.Schema:
    return probatio.Schema(
        {
            probatio.Optional(CONF_FW_URL): selector.TextSelector(
                selector.TextSelectorConfig(type=selector.TextSelectorType.URL)
            ),
            probatio.Optional(CONF_FW_REPOSITORY): selector.TextSelector(),
            probatio.Optional(
                CONF_FW_BRANCH, default=DEFAULT_FW_BRANCH
            ): selector.TextSelector(),
            probatio.Optional(
                CONF_FW_PATH, default=DEFAULT_FW_PATHS[kind]
            ): selector.TextSelector(),
            probatio.Optional(CONF_FW_USERNAME): selector.TextSelector(),
            probatio.Optional(CONF_FW_TOKEN): selector.TextSelector(
                selector.TextSelectorConfig(type=selector.TextSelectorType.PASSWORD)
            ),
        }
    )


FIRMWARE_SOURCE_SCHEMA = probatio.Schema(
    {
        probatio.Required(kind): section(
            _source_section_schema(kind), {"collapsed": kind == "slave"}
        )
        for kind in FW_KINDS
    }
)

_SOURCE_ERRORS = {
    "auth": "invalid_auth",
    "not_found": "repo_not_found",
    "no_file": "no_firmware_file",
    "cannot_connect": "cannot_connect",
}


class FanMasterOptionsFlow(OptionsFlowWithReload):
    """Handle the options of a Fan Master."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Show the options menu."""
        return self.async_show_menu(
            step_id="init", menu_options=["general", "firmware_source"]
        )

    async def async_step_general(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Manage polling interval and diagnostic port."""
        if user_input is not None:
            return self.async_create_entry(
                data={
                    **self.config_entry.options,
                    CONF_SCAN_INTERVAL: int(user_input[CONF_SCAN_INTERVAL]),
                    CONF_DIAG_PORT: int(user_input[CONF_DIAG_PORT]),
                }
            )

        return self.async_show_form(
            step_id="general",
            data_schema=self.add_suggested_values_to_schema(
                OPTIONS_SCHEMA, self.config_entry.options
            ),
        )

    async def async_step_firmware_source(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Configure the Gitea firmware sources (stored in the entry options only)."""
        stored: dict[str, Any] = self.config_entry.options.get(CONF_FIRMWARE_SOURCE, {})
        errors: dict[str, str] = {}
        if user_input is not None:
            result: dict[str, dict[str, Any]] = {}
            for kind in FW_KINDS:
                data = {
                    key: (value.strip() if isinstance(value, str) else value)
                    for key, value in (user_input.get(kind) or {}).items()
                }
                old = stored.get(kind) or {}
                if not data.get(CONF_FW_TOKEN) and data.get(CONF_FW_URL):
                    # An empty token field keeps the stored token.
                    data[CONF_FW_TOKEN] = old.get(CONF_FW_TOKEN, "")
                if not data.get(CONF_FW_URL):
                    result[kind] = {}
                    continue
                result[kind] = data
                src = GiteaSource.from_options(data)
                if src is None:
                    errors[kind] = "repo_not_found"
                    continue
                try:
                    await async_test_source(self.hass, src)
                except FirmwareSourceError as err:
                    errors[kind] = _SOURCE_ERRORS.get(err.code, "cannot_connect")
                except Exception:
                    _LOGGER.exception("Unexpected error while testing %s source", kind)
                    errors[kind] = "unknown"
            if not errors:
                return self.async_create_entry(
                    data={**self.config_entry.options, CONF_FIRMWARE_SOURCE: result}
                )
            # Sections cannot carry field errors: show a base error naming the sections.
            suggested = {
                kind: {
                    k: v
                    for k, v in (user_input.get(kind) or {}).items()
                    if k != CONF_FW_TOKEN
                }
                for kind in FW_KINDS
            }
            first_error = errors.get("master") or errors["slave"]
            return self.async_show_form(
                step_id="firmware_source",
                data_schema=self.add_suggested_values_to_schema(
                    FIRMWARE_SOURCE_SCHEMA, suggested
                ),
                errors={"base": first_error},
                description_placeholders={
                    "sources": ", ".join(
                        k for k in FW_KINDS if errors.get(k) == first_error
                    )
                },
            )

        suggested = {
            kind: {
                k: v for k, v in (stored.get(kind) or {}).items() if k != CONF_FW_TOKEN
            }
            for kind in FW_KINDS
        }
        return self.async_show_form(
            step_id="firmware_source",
            data_schema=self.add_suggested_values_to_schema(
                FIRMWARE_SOURCE_SCHEMA, suggested
            ),
            description_placeholders={"sources": ""},
        )
