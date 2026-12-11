"""Hot water heat pump: the holiday mode and disinfection of Gree+.

Gree+ sends each of them as one command with the setting it keeps: holiday
mode with its number of days, disinfection with its interval in days and
its hour. Captured from the app on a unit whose settings were 7 days and
12 h:

    {"opt": ["HolidaySwitch", "HolidayCycle"], "p": [1, 7]}
    {"opt": ["DisinfectSwitch", "DisinfectCycle", "DisinfectHour"], "p": [1, 7, 12]}
"""

from __future__ import annotations

from typing import Any

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError

from .common import call
from .fake_cloud import FakeUnit

HOLIDAY = "switch.water_heater_holiday_mode"
DISINFECTION = "switch.water_heater_disinfection"


@pytest.fixture
async def unit(cloud, setup_integration) -> FakeUnit:
    unit = cloud.add("hwhp")
    await setup_integration()
    unit.forget()
    return unit


async def test_the_settings_are_read(cloud, setup_integration) -> None:
    """The days and the hour travel with every command, so they are polled."""
    unit = cloud.add("hwhp")
    await setup_integration()
    asked = {column for request in unit.status_requests for column in request}
    assert {"HolidayCycle", "DisinfectCycle", "DisinfectHour"} <= asked
    assert all(len(request) <= 40 for request in unit.status_requests)


async def test_both_are_off(hass: HomeAssistant, unit: FakeUnit) -> None:
    assert hass.states.get(HOLIDAY).state == "off"
    assert hass.states.get(DISINFECTION).state == "off"


@pytest.mark.parametrize(
    ("entity", "service", "command"),
    [
        (HOLIDAY, "turn_on", {"HolidaySwitch": 1, "HolidayCycle": 7}),
        (HOLIDAY, "turn_off", {"HolidaySwitch": 0, "HolidayCycle": 7}),
        (DISINFECTION, "turn_on", {"DisinfectSwitch": 1, "DisinfectCycle": 7, "DisinfectHour": 12}),
        (DISINFECTION, "turn_off", {"DisinfectSwitch": 0, "DisinfectCycle": 7, "DisinfectHour": 12}),
    ],
)
async def test_one_command_as_gree_plus_sends_it(
    hass: HomeAssistant, unit: FakeUnit, entity: str, service: str, command: dict[str, Any]
) -> None:
    await call(hass, "switch", service, entity)
    assert unit.commands == [command]


@pytest.mark.parametrize(
    ("entity", "flag"),
    [(HOLIDAY, "HolidaySwitch"), (DISINFECTION, "DisinfectSwitch")],
)
async def test_the_state_follows(
    hass: HomeAssistant, unit: FakeUnit, poll, entity: str, flag: str
) -> None:
    await call(hass, "switch", "turn_on", entity)
    assert hass.states.get(entity).state == "on"
    await poll()
    assert unit.state[flag] == 1
    assert hass.states.get(entity).state == "on"


async def test_the_settings_of_the_unit_are_kept(
    hass: HomeAssistant, unit: FakeUnit, poll
) -> None:
    """Whatever the app last set is sent back unchanged."""
    unit.state.update(HolidayCycle=14, DisinfectCycle=3, DisinfectHour=2)
    await poll()
    unit.forget()
    await call(hass, "switch", "turn_on", HOLIDAY)
    await call(hass, "switch", "turn_on", DISINFECTION)
    assert unit.commands == [
        {"HolidaySwitch": 1, "HolidayCycle": 14},
        {"DisinfectSwitch": 1, "DisinfectCycle": 3, "DisinfectHour": 2},
    ]


async def test_nothing_is_sent_without_the_settings(
    hass: HomeAssistant, cloud, setup_integration
) -> None:
    """A unit that does not report its days gets no guessed value."""
    unit = cloud.add("hwhp")
    del unit.state["HolidayCycle"]
    unit.unknown_columns = "omit"
    await setup_integration()
    unit.forget()
    with pytest.raises(HomeAssistantError):
        await call(hass, "switch", "turn_on", HOLIDAY)
    assert unit.commands == []


async def test_an_unacknowledged_command_is_an_error(
    hass: HomeAssistant, unit: FakeUnit, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("custom_components.gree_cloud.hwhp_functions.HWHP_COMMAND_TIMEOUT", 0.25)
    unit.acks_commands = False
    unit.executes_commands = False
    with pytest.raises(HomeAssistantError, match="did not acknowledge the command"):
        await call(hass, "switch", "turn_on", HOLIDAY)
    assert unit.commands == [{"HolidaySwitch": 1, "HolidayCycle": 7}]
    assert hass.states.get(HOLIDAY).state == "off"


# -- the settings ---------------------------------------------------------
#
# Changing one in Gree+ sends the whole command again, with the function on and
# the new value (captured: 7 -> 8 days, then 30 days and 23 h):
#
#     {"opt": ["DisinfectSwitch", "DisinfectCycle", "DisinfectHour"], "p": [1, 8, 12]}
#     {"opt": ["DisinfectSwitch", "DisinfectCycle", "DisinfectHour"], "p": [1, 30, 23]}
#
# With the function off the unit acknowledges such a command and keeps its old
# values (tried on a unit: [0, 7, 23] and [0, 7, 12] left 30 days and 23 h), so
# a setting can only be changed while its function is on, as in the app.

HOLIDAY_DAYS = "number.water_heater_holiday_days"
INTERVAL = "number.water_heater_disinfection_interval"
HOUR = "number.water_heater_disinfection_hour"
FUNCTION = {HOLIDAY_DAYS: HOLIDAY, INTERVAL: DISINFECTION, HOUR: DISINFECTION}


async def test_the_settings_are_shown(hass: HomeAssistant, unit: FakeUnit) -> None:
    """Also while the function is off: they are what turning it on will use."""
    days = hass.states.get(HOLIDAY_DAYS)
    assert days.state == "7"
    assert (days.attributes["min"], days.attributes["max"]) == (3, 120)
    assert days.attributes["unit_of_measurement"] == "d"
    interval = hass.states.get(INTERVAL)
    assert interval.state == "7"
    assert (interval.attributes["min"], interval.attributes["max"]) == (1, 30)
    assert interval.attributes["unit_of_measurement"] == "d"
    hour = hass.states.get(HOUR)
    assert hour.state == "12"
    assert (hour.attributes["min"], hour.attributes["max"]) == (0, 23)


@pytest.mark.parametrize(
    ("entity", "value", "command"),
    [
        (HOLIDAY_DAYS, 6, {"HolidaySwitch": 1, "HolidayCycle": 6}),
        (INTERVAL, 8, {"DisinfectSwitch": 1, "DisinfectCycle": 8, "DisinfectHour": 12}),
        (HOUR, 23, {"DisinfectSwitch": 1, "DisinfectCycle": 7, "DisinfectHour": 23}),
    ],
)
async def test_a_setting_is_sent_with_the_function_on(
    hass: HomeAssistant, unit: FakeUnit, poll, entity: str, value: int, command: dict[str, Any]
) -> None:
    await call(hass, "switch", "turn_on", FUNCTION[entity])
    unit.forget()
    await call(hass, "number", "set_value", entity, value=value)
    assert unit.commands == [command]
    assert hass.states.get(entity).state == str(value)
    await poll()
    assert hass.states.get(entity).state == str(value)
    assert hass.states.get(FUNCTION[entity]).state == "on"


async def test_turning_off_keeps_the_settings(
    hass: HomeAssistant, unit: FakeUnit
) -> None:
    await call(hass, "switch", "turn_on", DISINFECTION)
    await call(hass, "number", "set_value", INTERVAL, value=30)
    await call(hass, "number", "set_value", HOUR, value=23)
    unit.forget()
    await call(hass, "switch", "turn_off", DISINFECTION)
    assert unit.commands == [
        {"DisinfectSwitch": 0, "DisinfectCycle": 30, "DisinfectHour": 23},
    ]


@pytest.mark.parametrize("entity", [HOLIDAY_DAYS, INTERVAL, HOUR])
async def test_nothing_is_sent_while_the_function_is_off(
    hass: HomeAssistant, unit: FakeUnit, entity: str
) -> None:
    """The unit would acknowledge it and ignore it."""
    with pytest.raises(HomeAssistantError, match="is off"):
        await call(hass, "number", "set_value", entity, value=8)
    assert unit.commands == []
    assert hass.states.get(FUNCTION[entity]).state == "off"


@pytest.mark.parametrize(
    ("entity", "value"),
    [(HOLIDAY_DAYS, 2), (HOLIDAY_DAYS, 121), (INTERVAL, 31), (INTERVAL, 0), (HOUR, 24)],
)
async def test_nothing_is_sent_out_of_range(
    hass: HomeAssistant, unit: FakeUnit, entity: str, value: int
) -> None:
    await call(hass, "switch", "turn_on", FUNCTION[entity])
    unit.forget()
    with pytest.raises(Exception):
        await call(hass, "number", "set_value", entity, value=value)
    assert unit.commands == []
