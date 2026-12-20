"""Climate entities of the Fan Master fan controllers."""

from homeassistant.components.climate import (
    ClimateEntity,
    ClimateEntityFeature,
    HVACAction,
    HVACMode,
)
from homeassistant.const import UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import (
    DOMAIN,
    OPERATING_MODE_AUTO,
    OPERATING_MODE_BOOST,
    OPERATING_MODES,
    PRESET_BOOST,
    PRESET_NONE,
    REG_OPERATING_MODE,
)
from .coordinator import FanMasterConfigEntry, FanMasterCoordinator
from .entity import FanMasterSlaveEntity, async_setup_slave_entities

PARALLEL_UPDATES = 1

HVAC_TO_REGISTER: dict[HVACMode, int] = {
    HVACMode.OFF: OPERATING_MODES.index("off"),
    HVACMode.AUTO: OPERATING_MODES.index("auto"),
    HVACMode.HEAT: OPERATING_MODES.index("heating"),
    HVACMode.COOL: OPERATING_MODES.index("cooling"),
}
REGISTER_TO_HVAC: dict[int, HVACMode] = {
    value: mode for mode, value in HVAC_TO_REGISTER.items()
}

# Order matches the active mode register (0..3)
ACTIVE_MODE_TO_ACTION: dict[int, HVACAction] = {
    0: HVACAction.OFF,
    1: HVACAction.FAN,
    2: HVACAction.HEATING,
    3: HVACAction.COOLING,
}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: FanMasterConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the climate entities."""
    async_setup_slave_entities(
        entry,
        async_add_entities,
        lambda coordinator, slave_id: [FanMasterClimate(coordinator, slave_id)],
    )


class FanMasterClimate(FanMasterSlaveEntity, ClimateEntity):
    """Climate entity of one fan controller."""

    _attr_translation_key = "fan_controller"
    _attr_name = None
    _attr_native_temperature_unit = UnitOfTemperature.CELSIUS
    _attr_hvac_modes = [HVACMode.OFF, HVACMode.AUTO, HVACMode.HEAT, HVACMode.COOL]
    _attr_preset_modes = [PRESET_NONE, PRESET_BOOST]
    _attr_supported_features = (
        ClimateEntityFeature.TURN_ON
        | ClimateEntityFeature.TURN_OFF
        | ClimateEntityFeature.PRESET_MODE
    )

    def __init__(self, coordinator: FanMasterCoordinator, slave_id: int) -> None:
        """Initialize the climate entity."""
        super().__init__(coordinator, slave_id, "climate")

    @property
    def native_current_temperature(self) -> float | None:
        """Return the room temperature."""
        slave = self.slave
        return slave.room_temp if slave else None

    @property
    def current_humidity(self) -> float | None:
        """Return the room humidity."""
        slave = self.slave
        return slave.humidity if slave else None

    @property
    def hvac_mode(self) -> HVACMode | None:
        """Return the operating mode."""
        slave = self.slave
        if slave is None or slave.operating_mode is None:
            return None
        if slave.operating_mode == OPERATING_MODE_BOOST:
            return HVACMode.AUTO
        return REGISTER_TO_HVAC.get(slave.operating_mode)

    @property
    def hvac_action(self) -> HVACAction | None:
        """Return what the device is currently doing."""
        slave = self.slave
        if slave is None or slave.active_mode is None:
            return None
        return ACTIVE_MODE_TO_ACTION.get(slave.active_mode)

    @property
    def preset_mode(self) -> str | None:
        """Return the active preset."""
        slave = self.slave
        if slave is None or slave.operating_mode is None:
            return None
        if slave.operating_mode == OPERATING_MODE_BOOST:
            return PRESET_BOOST
        return PRESET_NONE

    async def async_set_hvac_mode(self, hvac_mode: HVACMode) -> None:
        """Set the operating mode."""
        if (value := HVAC_TO_REGISTER.get(hvac_mode)) is None:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="unsupported_hvac_mode",
                translation_placeholders={"mode": str(hvac_mode)},
            )
        await self.coordinator.async_write_slave(
            self.slave_id, REG_OPERATING_MODE, value
        )

    async def async_set_preset_mode(self, preset_mode: str) -> None:
        """Enable or disable boost."""
        if preset_mode == PRESET_BOOST:
            value = OPERATING_MODE_BOOST
        else:
            value = OPERATING_MODE_AUTO
        await self.coordinator.async_write_slave(
            self.slave_id, REG_OPERATING_MODE, value
        )

    async def async_turn_on(self) -> None:
        """Turn on in automatic mode."""
        await self.async_set_hvac_mode(HVACMode.AUTO)

    async def async_turn_off(self) -> None:
        """Turn off."""
        await self.async_set_hvac_mode(HVACMode.OFF)
