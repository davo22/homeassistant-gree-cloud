"""Native heatpump setpoints, exposed only with approved device-specific limits."""

from dataclasses import dataclass

from homeassistant.components.number import (
    NumberDeviceClass,
    NumberEntity,
    NumberEntityDescription,
    NumberMode,
)
from homeassistant.const import UnitOfTemperature, UnitOfTime

from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.dispatcher import async_dispatcher_connect

from .const import (
    DISPATCH_DEVICE_DISCOVERED,
    HWHP_PROP_DISINFECT_CYCLE,
    HWHP_PROP_DISINFECT_HOUR,
    HWHP_PROP_HOLIDAY_CYCLE,
)
from .coordinator import is_heatpump_device, is_hwhp_device
from .entity import GreeCloudEntity
from .heatpump import SETPOINTS, COOLING_SETPOINTS, setpoint
from .hwhp_functions import HWHP_DISINFECTION, HWHP_HOLIDAY, hwhp_send_function


@dataclass(kw_only=True, frozen=True)
class HWHPNumberEntityDescription(NumberEntityDescription):
    """A setting of a hot water heat pump function; key is its property."""

    function: tuple[str, ...]


# Ranges as Gree+ offers them; 30 days and 23 h were sent and accepted. A unit
# acknowledges a new value sent with its function off and keeps the old one, so
# a value is only sent while the function is on, as Gree+ does.
HWHP_NUMBERS: tuple[HWHPNumberEntityDescription, ...] = (
    HWHPNumberEntityDescription(
        key=HWHP_PROP_HOLIDAY_CYCLE,
        translation_key="hwhp_holiday_days",
        function=HWHP_HOLIDAY,
        native_min_value=3,
        native_max_value=120,
        native_step=1,
        native_unit_of_measurement=UnitOfTime.DAYS,
        mode=NumberMode.BOX,
    ),
    HWHPNumberEntityDescription(
        key=HWHP_PROP_DISINFECT_CYCLE,
        translation_key="hwhp_disinfection_interval",
        function=HWHP_DISINFECTION,
        native_min_value=1,
        native_max_value=30,
        native_step=1,
        native_unit_of_measurement=UnitOfTime.DAYS,
        mode=NumberMode.BOX,
    ),
    HWHPNumberEntityDescription(
        key=HWHP_PROP_DISINFECT_HOUR,
        translation_key="hwhp_disinfection_hour",
        function=HWHP_DISINFECTION,
        native_min_value=0,
        native_max_value=23,
        native_step=1,
        mode=NumberMode.BOX,
    ),
)


async def async_setup_entry(hass, entry, async_add_entities):
    """Do not advertise controls whose write ranges are unverified."""
    @callback
    def init_device(coordinator):
        if is_hwhp_device(coordinator):
            async_add_entities(
                HWHPNumber(coordinator, description) for description in HWHP_NUMBERS
            )
            return
        if not is_heatpump_device(coordinator) or coordinator.device_kind != "heatpump":
            return
        entities = []
        policy = coordinator.device.write_policy
        for key in (*SETPOINTS, *COOLING_SETPOINTS):
            if (
                key in policy.approved
                and key in policy.limits
                and setpoint(coordinator.data or {}, key) is not None
            ):
                entities.append(HeatPumpNumber(coordinator, key))
        async_add_entities(entities)

    for coordinator in entry.runtime_data.coordinators:
        init_device(coordinator)
    entry.async_on_unload(
        async_dispatcher_connect(hass, DISPATCH_DEVICE_DISCOVERED, init_device)
    )


class HeatPumpNumber(GreeCloudEntity, NumberEntity):
    """One atomic setpoint; actual state changes only after confirmed readback."""

    _attr_device_class = NumberDeviceClass.TEMPERATURE
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    _attr_native_step = 1
    _attr_mode = NumberMode.BOX

    def __init__(self, coordinator, key):
        super().__init__(coordinator)
        self.key = key
        self._attr_translation_key = (SETPOINTS | COOLING_SETPOINTS)[key]
        self._attr_unique_id = (
            f"{coordinator.device.device_info.mac}_versati_number_{key}"
        )
        self._attr_native_min_value, self._attr_native_max_value = (
            coordinator.device.write_policy.limits[key]
        )

    @property
    def native_value(self):
        return setpoint(self.coordinator.data or {}, self.key)

    async def async_set_native_value(self, value):
        await self.coordinator.async_heatpump_command(self.key, value)


class HWHPNumber(GreeCloudEntity, NumberEntity):
    """Days or hour of a hot water heat pump function, sent the way Gree+ does."""

    entity_description: HWHPNumberEntityDescription

    def __init__(self, coordinator, description: HWHPNumberEntityDescription) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = (
            f"{coordinator.device.device_info.mac}_hwhp_{description.key}"
        )

    @property
    def native_value(self) -> int | None:
        value = self.coordinator.device.raw_properties.get(self.entity_description.key)
        return value if isinstance(value, int) else None

    async def async_set_native_value(self, value: float) -> None:
        description = self.entity_description
        if self.coordinator.device.raw_properties.get(description.function[0]) != 1:
            name = "Holiday mode" if description.function == HWHP_HOLIDAY else "Disinfection"
            raise HomeAssistantError(
                f"{name} is off: turn it on to change this, the unit ignores it while off"
            )
        await hwhp_send_function(
            self.coordinator, description.function, {description.key: int(value)}
        )
