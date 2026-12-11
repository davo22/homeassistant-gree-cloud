"""Holiday mode and disinfection of a hot water heat pump.

Gree+ sends each function as one command: its flag followed by its settings,
always all of them, also when only one changes. Captured from the app:

    {"opt": ["HolidaySwitch", "HolidayCycle"], "p": [1, 7]}
    {"opt": ["DisinfectSwitch", "DisinfectCycle", "DisinfectHour"], "p": [1, 8, 12]}

The switch and number entities send the same, taking every value they do not
change from what the unit last reported, so nothing set in the app is lost.
"""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

from homeassistant.exceptions import HomeAssistantError

from .const import (
    HWHP_PROP_DISINFECT_CYCLE,
    HWHP_PROP_DISINFECT_HOUR,
    HWHP_PROP_DISINFECT_ON,
    HWHP_PROP_HOLIDAY,
    HWHP_PROP_HOLIDAY_CYCLE,
)

if TYPE_CHECKING:
    from .coordinator import CloudDeviceDataUpdateCoordinator

HWHP_COMMAND_TIMEOUT = 10.0

# Each function's command, in the order Gree+ sends it: flag first.
HWHP_HOLIDAY = (HWHP_PROP_HOLIDAY, HWHP_PROP_HOLIDAY_CYCLE)
HWHP_DISINFECTION = (
    HWHP_PROP_DISINFECT_ON,
    HWHP_PROP_DISINFECT_CYCLE,
    HWHP_PROP_DISINFECT_HOUR,
)


async def hwhp_send_function(
    coordinator: CloudDeviceDataUpdateCoordinator,
    keys: tuple[str, ...],
    changes: dict[str, int],
) -> None:
    """Send one function with *changes* applied and wait for the acknowledgement.

    Accepted values are written into the raw properties right away and a
    refresh is requested so the next poll confirms them.
    """
    device = coordinator.device
    values = {key: changes.get(key, device.raw_properties.get(key)) for key in keys}
    missing = [key for key, value in values.items() if not isinstance(value, int)]
    if missing:
        raise HomeAssistantError(
            f"{device.device_info.name} has not reported {', '.join(missing)} yet"
        )
    opt, p = list(values), list(values.values())
    try:
        reply = await device.send_command(
            opt, p, strict_ack=True, timeout=HWHP_COMMAND_TIMEOUT
        )
    except asyncio.TimeoutError as err:
        raise HomeAssistantError(
            f"{device.device_info.name} did not acknowledge the command"
        ) from err
    except Exception as err:  # transport errors (MQTT disconnected, ...)
        raise HomeAssistantError(
            f"Could not send the command to {device.device_info.name}: {err}"
        ) from err
    if isinstance(reply, dict) and reply.get("r") not in (None, 200):
        raise HomeAssistantError(
            f"{device.device_info.name} rejected the command (r={reply.get('r')})"
        )
    device.raw_properties.update(values)
    coordinator.async_update_listeners()
    await coordinator.async_request_refresh()
