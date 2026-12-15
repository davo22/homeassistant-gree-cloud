"""Versati air-to-water heat pumps (model 9300): commands and their safeguards.

Two recorded units. Series 7 (#47) answers status requests and is running in
heat + hot water. Series 1, a Versati 5 (#75), never answers one: it reports
its whole state by itself, also after every command, and it has a power flag
per heating zone that goes along with the power.

A command counts only once the unit shows the new value: an acknowledgement
alone is not enough, and a write is never repeated.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import entity_registry as er

from custom_components.gree_cloud import sensor as sensor_platform

from .common import call
from .conftest import settle
from .fake_cloud import FakeUnit

# Series 7
WATER7 = "climate.versati_hydraulic_heating"
MODE7 = "select.versati_heat_pump_mode"
POWER7 = "switch.versati_global_heat_pump_power"
TANK7 = "water_heater.versati_hot_water"

# Series 1
WATER1 = "climate.heat_pump_hydraulic_heating"
ROOM1 = "climate.heat_pump_room_thermostat"
MODE1 = "select.heat_pump_heat_pump_mode"
POWER1 = "switch.heat_pump_global_heat_pump_power"
TANK1 = "water_heater.heat_pump_hot_water"

# The function buttons of Gree+ on a series 1 unit, by the property behind each.
FUNCTIONS1 = {
    "switch.heat_pump_quiet_mode": "Quiet",
    "switch.heat_pump_weather_dependent_mode": "SvSt",
    "switch.heat_pump_disinfection": "SwDisFct",
    "switch.heat_pump_fast_hot_water": "FastHtWter",
}

ZONES_ON = {"Pow": 1, "ZonePow1": 1, "ZonePow2": 1}
ZONES_OFF = {"Pow": 0, "ZonePow1": 0, "ZonePow2": 0}


@pytest.fixture
async def series7(cloud, setup_integration) -> FakeUnit:
    unit = cloud.add("versati_series7")
    await setup_integration()
    unit.forget()
    return unit


@pytest.fixture
def series1(hass: HomeAssistant, cloud, setup_integration):
    """Set a series 1 unit up in the given state, after its first report."""

    async def series1(**state: Any) -> FakeUnit:
        unit = cloud.add("versati_series1", state=state)
        await setup_integration()
        await cloud.push(unit)
        await settle(hass, cloud)
        unit.forget()
        return unit

    return series1


# -- series 7 -----------------------------------------------------------


@pytest.mark.parametrize(
    ("domain", "service", "entity", "data", "commands"),
    [
        ("climate", "set_temperature", WATER7, {"temperature": 42}, [{"HeWatOutTemSet": 42}]),
        ("climate", "set_hvac_mode", WATER7, {"hvac_mode": "off"}, [{"Pow": 0}]),
        ("climate", "turn_off", WATER7, {}, [{"Pow": 0}]),
        # Already heating.
        ("climate", "set_hvac_mode", WATER7, {"hvac_mode": "heat"}, []),
        ("number", "set_value", "number.versati_heating_water_target", {"value": 42}, [{"HeWatOutTemSet": 42}]),
        ("number", "set_value", "number.versati_heating_room_target", {"value": 22}, [{"HeHomTemSet": 22}]),
        ("number", "set_value", "number.versati_dhw_target", {"value": 50}, [{"WatBoxTemSet": 50}]),
        ("water_heater", "set_temperature", TANK7, {"temperature": 52}, [{"WatBoxTemSet": 52}]),
        ("select", "select_option", MODE7, {"option": "hot_water"}, [{"Mod": 2}]),
        ("select", "select_option", MODE7, {"option": "heat"}, [{"Mod": 1}]),
        ("climate", "set_preset_mode", WATER7, {"preset_mode": "hot_water"}, [{"Mod": 2}]),
        ("switch", "turn_off", POWER7, {}, [{"Pow": 0}]),
    ],
)
async def test_series7_command(
    hass: HomeAssistant,
    cloud,
    series7: FakeUnit,
    domain: str,
    service: str,
    entity: str,
    data: dict[str, Any],
    commands: list[dict[str, Any]],
) -> None:
    await call(hass, domain, service, entity, **data)
    assert series7.commands == commands
    # What was written is what the unit holds, and what Home Assistant shows.
    for command in commands:
        for key, value in command.items():
            assert series7.state[key] == value


async def test_a_command_is_read_back_before_it_shows(
    hass: HomeAssistant, cloud, series7: FakeUnit
) -> None:
    await call(hass, "climate", "set_temperature", WATER7, temperature=42)
    assert [pack["t"] for pack in series7.received] == ["cmd", "status"]
    assert hass.states.get(WATER7).attributes["temperature"] == 42
    assert hass.states.get("number.versati_heating_water_target").state == "42.0"


async def test_switching_on(hass: HomeAssistant, cloud, setup_integration) -> None:
    unit = cloud.add("versati_series7", state={"Pow": 0})
    await setup_integration()
    assert hass.states.get(WATER7).state == "off"
    unit.forget()

    await call(hass, "climate", "set_hvac_mode", WATER7, hvac_mode="heat")
    assert unit.commands == [{"Pow": 1}]
    assert hass.states.get(WATER7).state == "heat"
    assert hass.states.get(POWER7).state == "on"


async def test_heating_from_hot_water_only_keeps_the_hot_water(
    hass: HomeAssistant, cloud, setup_integration
) -> None:
    """The mode goes first: a unit that is off takes it for certain."""
    unit = cloud.add("versati_series7", state={"Pow": 0, "Mod": 2})
    await setup_integration()
    unit.forget()

    await call(hass, "climate", "set_hvac_mode", WATER7, hvac_mode="heat")
    assert unit.commands == [{"Mod": 4}, {"Pow": 1}]
    assert hass.states.get(WATER7).state == "heat"
    assert hass.states.get(MODE7).state == "heat_hot_water"


async def test_hot_water_only_shows_the_heating_as_off(
    hass: HomeAssistant, cloud, setup_integration
) -> None:
    cloud.add("versati_series7", state={"Mod": 2})
    await setup_integration()
    assert hass.states.get(WATER7).state == "off"
    assert hass.states.get(POWER7).state == "on"
    assert hass.states.get(MODE7).state == "hot_water"


@pytest.mark.parametrize(
    ("domain", "service", "entity", "data"),
    [
        ("select", "select_option", MODE7, {"option": "hot_water"}),
        ("climate", "set_preset_mode", WATER7, {"preset_mode": "hot_water"}),
    ],
)
async def test_the_mode_never_switches_the_unit_on(
    hass: HomeAssistant,
    cloud,
    setup_integration,
    domain: str,
    service: str,
    entity: str,
    data: dict[str, Any],
) -> None:
    unit = cloud.add("versati_series7", state={"Pow": 0})
    await setup_integration()
    unit.forget()
    await call(hass, domain, service, entity, **data)
    assert unit.commands == [{"Mod": 2}]
    assert unit.state["Pow"] == 0


async def test_the_thermostat_offers_the_modes_of_the_unit(
    hass: HomeAssistant, cloud, series7: FakeUnit
) -> None:
    """As presets, the same ones as the mode select, and the two follow each other."""
    shown = hass.states.get(WATER7)
    assert shown.attributes["preset_modes"] == hass.states.get(MODE7).attributes["options"]
    assert shown.attributes["preset_modes"] == ["heat", "hot_water", "heat_hot_water"]
    assert shown.attributes["preset_mode"] == "heat_hot_water"

    await call(hass, "climate", "set_preset_mode", WATER7, preset_mode="heat")
    assert hass.states.get(WATER7).attributes["preset_mode"] == "heat"
    assert hass.states.get(MODE7).state == "heat"

    # Hot water only: the heating circuit is off, the unit is not.
    await call(hass, "select", "select_option", MODE7, option="hot_water")
    shown = hass.states.get(WATER7)
    assert (shown.state, shown.attributes["preset_mode"]) == ("off", "hot_water")
    assert series7.state["Pow"] == 1


async def test_a_mode_the_unit_does_not_have_is_never_sent(
    hass: HomeAssistant, cloud, series7: FakeUnit
) -> None:
    with pytest.raises((ServiceValidationError, HomeAssistantError)):
        await call(hass, "climate", "set_preset_mode", WATER7, preset_mode="cool")
    assert series7.received == []


async def test_mode_and_setpoint_in_one_call_are_refused(
    hass: HomeAssistant, cloud, series7: FakeUnit
) -> None:
    """Two commands of which the second may fail would leave half a change."""
    with pytest.raises(HomeAssistantError, match="Send mode and setpoint separately"):
        await call(hass, "climate", "set_temperature", WATER7, temperature=42, hvac_mode="heat")
    assert series7.commands == []


@pytest.mark.parametrize(
    ("domain", "service", "entity", "data"),
    [
        ("climate", "set_temperature", WATER7, {"temperature": 61}),
        ("climate", "set_temperature", WATER7, {"temperature": 19}),
        ("number", "set_value", "number.versati_dhw_target", {"value": 61}),
        ("number", "set_value", "number.versati_dhw_target", {"value": 39}),
        ("number", "set_value", "number.versati_heating_room_target", {"value": 31}),
        ("water_heater", "set_temperature", TANK7, {"temperature": 61}),
        ("water_heater", "set_temperature", TANK7, {"temperature": 39}),
    ],
)
async def test_a_setpoint_outside_the_limits_is_never_sent(
    hass: HomeAssistant,
    cloud,
    series7: FakeUnit,
    domain: str,
    service: str,
    entity: str,
    data: dict[str, Any],
) -> None:
    with pytest.raises((ServiceValidationError, HomeAssistantError)):
        await call(hass, domain, service, entity, **data)
    assert series7.received == []


async def test_an_unacknowledged_command_is_an_error_and_not_repeated(
    hass: HomeAssistant, cloud, series7: FakeUnit
) -> None:
    series7.acks_commands = False
    series7.executes_commands = False
    with pytest.raises(HomeAssistantError, match="Command not confirmed; it may have executed. No retry."):
        await call(hass, "climate", "set_temperature", WATER7, temperature=42)
    assert series7.commands == [{"HeWatOutTemSet": 42}]
    assert hass.states.get(WATER7).attributes["temperature"] == 40


async def test_a_rejected_command_is_an_error(hass: HomeAssistant, cloud, series7: FakeUnit) -> None:
    series7.command_result = 400
    with pytest.raises(HomeAssistantError, match="Command not confirmed"):
        await call(hass, "climate", "set_temperature", WATER7, temperature=42)
    assert series7.commands == [{"HeWatOutTemSet": 42}]


async def test_an_acknowledged_command_the_unit_did_not_apply_is_an_error(
    hass: HomeAssistant, cloud, series7: FakeUnit
) -> None:
    """The unit says yes and keeps the old value: three reads, one write."""
    series7.refuses = {"Mod"}
    with pytest.raises(HomeAssistantError, match="the applied value could not be confirmed"):
        await call(hass, "select", "select_option", MODE7, option="hot_water")
    assert series7.commands == [{"Mod": 2}]
    assert len(series7.status_requests) == 3
    assert hass.states.get(MODE7).state == "heat_hot_water"


@pytest.mark.parametrize(
    "state",
    [
        # A series nobody has checked the columns and modes of.
        {"VersatiSeries": 3},
        # Fahrenheit: the limits are in Celsius.
        {"TemUn": 1},
    ],
)
async def test_an_unverified_unit_is_read_only(
    hass: HomeAssistant, cloud, setup_integration, state: dict[str, Any]
) -> None:
    unit = cloud.add("versati_series7", state=state)
    await setup_integration()

    assert hass.states.get("sensor.versati_water_outlet_temperature").state == "36.2"
    shown = hass.states.get(WATER7)
    assert shown.state == "heat"
    assert shown.attributes["writes_enabled"] is False
    assert shown.attributes["supported_features"] == 0
    assert "preset_modes" not in shown.attributes
    for domain in ("number", "select", "switch", "water_heater"):
        assert hass.states.async_entity_ids(domain) == []

    unit.forget()
    with pytest.raises(HomeAssistantError):
        await call(hass, "climate", "set_hvac_mode", WATER7, hvac_mode="off")
    assert unit.commands == []


async def test_hot_water_tank(hass: HomeAssistant, cloud, series7: FakeUnit) -> None:
    """The tank by its own temperature and target, apart from the heating water."""
    assert er.async_get(hass).async_get(TANK7).unique_id == "aa0000000006_versati_dhw"

    tank = hass.states.get(TANK7)
    assert (tank.state, tank.attributes["current_temperature"], tank.attributes["temperature"]) == ("heat_pump", 47.5, 48)
    assert (tank.attributes["min_temp"], tank.attributes["max_temp"]) == (40, 60)

    await call(hass, "water_heater", "set_temperature", TANK7, temperature=52)
    assert hass.states.get(TANK7).attributes["temperature"] == 52
    assert hass.states.get("number.versati_dhw_target").state == "52.0"
    # The heating water is another thermostat with another target.
    assert hass.states.get(WATER7).attributes["temperature"] == 40


@pytest.mark.parametrize(
    ("state", "shown"),
    [
        ({"Pow": 1, "Mod": 2}, "heat_pump"),
        ({"Pow": 1, "Mod": 3}, "heat_pump"),
        ({"Pow": 1, "Mod": 4}, "heat_pump"),
        # Running, but for the heating or the cooling only.
        ({"Pow": 1, "Mod": 1}, "off"),
        ({"Pow": 1, "Mod": 5}, "off"),
        ({"Pow": 0, "Mod": 4}, "off"),
    ],
)
async def test_hot_water_is_on_in_the_modes_that_include_it(
    hass: HomeAssistant, cloud, setup_integration, state: dict[str, Any], shown: str
) -> None:
    cloud.add("versati_series7", state=state)
    await setup_integration()
    assert hass.states.get(TANK7).state == shown


async def test_no_hot_water_entity_without_a_tank_sensor(
    hass: HomeAssistant, cloud, setup_integration, poll
) -> None:
    """It appears, once, when the sensor starts reporting."""
    unit = cloud.add("versati_series7", state={"WatBoxTemHi": 70, "WatBoxTemLo": 0})
    await setup_integration()
    assert hass.states.get(WATER7) is not None
    assert hass.states.get(TANK7) is None

    unit.state.update(WatBoxTemHi=147, WatBoxTemLo=5)
    await poll()
    assert hass.states.get(TANK7).attributes["current_temperature"] == 47.5
    await poll()
    assert hass.states.async_entity_ids("water_heater") == [TANK7]


async def test_an_unknown_model_is_not_a_heat_pump(
    hass: HomeAssistant, cloud, setup_integration
) -> None:
    """Hydraulic columns alone are not enough: the model has to be a known one."""
    cloud.add("versati_series7", mid="9999")
    await setup_integration()
    assert hass.states.get(WATER7) is None
    assert hass.states.async_entity_ids("number") == []


# -- series 1 -----------------------------------------------------------


async def test_series1_thermostats(hass: HomeAssistant, cloud, series1) -> None:
    """Water and room thermostat of a running unit, as Gree+ shows them."""
    await series1(Pow=1, ZonePow1=1, ZonePow2=1, Mod=4, RmoHomTemHi=122, RmoHomTemLo=1)

    registry = er.async_get(hass)
    assert registry.async_get(WATER1).unique_id == "aa0000000005_versati_heating"
    assert registry.async_get(ROOM1).unique_id == "aa0000000005_versati_room_heating"

    water, room = hass.states.get(WATER1), hass.states.get(ROOM1)
    assert (water.state, water.attributes["current_temperature"], water.attributes["temperature"]) == ("heat", 22.8, 45)
    assert (water.attributes["min_temp"], water.attributes["max_temp"]) == (20, 60)
    assert (room.state, room.attributes["current_temperature"], room.attributes["temperature"]) == ("heat", 22.1, 21)
    assert (room.attributes["min_temp"], room.attributes["max_temp"]) == (18, 30)


@pytest.mark.parametrize(
    ("domain", "service", "entity", "data", "commands"),
    [
        # Power takes both zone flags along, as Gree+ does.
        ("climate", "set_hvac_mode", ROOM1, {"hvac_mode": "heat"}, [ZONES_ON]),
        ("climate", "turn_on", ROOM1, {}, [ZONES_ON]),
        ("climate", "set_hvac_mode", WATER1, {"hvac_mode": "heat"}, [ZONES_ON]),
        ("switch", "turn_on", POWER1, {}, [ZONES_ON]),
        ("climate", "set_temperature", ROOM1, {"temperature": 22}, [{"HeHomTemSet": 22}]),
        ("climate", "set_temperature", WATER1, {"temperature": 42}, [{"HeWatOutTemSet": 42}]),
        ("number", "set_value", "number.heat_pump_dhw_target", {"value": 52}, [{"WatBoxTemSet": 52}]),
        ("water_heater", "set_temperature", TANK1, {"temperature": 52}, [{"WatBoxTemSet": 52}]),
        ("select", "select_option", MODE1, {"option": "heat_hot_water"}, [{"Mod": 4}]),
        ("climate", "set_preset_mode", ROOM1, {"preset_mode": "heat_hot_water"}, [{"Mod": 4}]),
        ("climate", "set_preset_mode", WATER1, {"preset_mode": "hot_water"}, [{"Mod": 2}]),
        ("switch", "turn_on", "switch.heat_pump_quiet_mode", {}, [{"Quiet": 1}]),
        ("switch", "turn_off", "switch.heat_pump_weather_dependent_mode", {}, [{"SvSt": 0}]),
        ("switch", "turn_on", "switch.heat_pump_disinfection", {}, [{"SwDisFct": 1}]),
    ],
)
async def test_series1_command(
    hass: HomeAssistant,
    cloud,
    series1,
    domain: str,
    service: str,
    entity: str,
    data: dict[str, Any],
    commands: list[dict[str, Any]],
) -> None:
    unit = await series1()
    await call(hass, domain, service, entity, **data)
    assert unit.commands == commands


async def test_series1_switching_on_and_off(hass: HomeAssistant, cloud, series1) -> None:
    """Both thermostats and the switch show one unit."""
    unit = await series1()
    assert [hass.states.get(e).state for e in (WATER1, ROOM1, POWER1)] == ["off", "off", "off"]

    await call(hass, "climate", "set_hvac_mode", ROOM1, hvac_mode="heat")
    assert [hass.states.get(e).state for e in (WATER1, ROOM1, POWER1)] == ["heat", "heat", "on"]

    # Heating while heating sends nothing.
    unit.forget()
    await call(hass, "climate", "set_hvac_mode", ROOM1, hvac_mode="heat")
    assert unit.commands == []

    await call(hass, "climate", "turn_off", WATER1)
    assert unit.commands == [ZONES_OFF]
    assert [hass.states.get(e).state for e in (WATER1, ROOM1, POWER1)] == ["off", "off", "off"]


async def test_series1_is_confirmed_by_its_own_report(hass: HomeAssistant, cloud, series1) -> None:
    """No status request is answered, so the value comes from what the unit reports."""
    unit = await series1()
    await call(hass, "climate", "set_temperature", ROOM1, temperature=22)
    assert unit.state["HeHomTemSet"] == 22
    assert hass.states.get(ROOM1).attributes["temperature"] == 22
    assert hass.states.get(WATER1).attributes["temperature"] == 45


async def test_series1_zones_switched_separately_are_left_alone(
    hass: HomeAssistant, cloud, series1
) -> None:
    unit = await series1(Pow=1, ZonePow1=1, ZonePow2=0)
    await call(hass, "switch", "turn_off", POWER1)
    assert unit.commands == [{"Pow": 0}]
    assert unit.state["ZonePow1"] == 1


async def test_series1_hot_water_tank(hass: HomeAssistant, cloud, series1) -> None:
    """Tank temperature and hot water target, as Gree+ shows them (#75)."""
    unit = await series1(Pow=1, ZonePow1=1, ZonePow2=1, Mod=4)
    assert er.async_get(hass).async_get(TANK1).unique_id == "aa0000000005_versati_dhw"

    tank = hass.states.get(TANK1)
    assert (tank.state, tank.attributes["current_temperature"], tank.attributes["temperature"]) == ("heat_pump", 54.8, 50)
    # Gree+ lets this unit go up to 80; a series 7 stays at 60.
    assert (tank.attributes["min_temp"], tank.attributes["max_temp"]) == (40, 80)

    await cloud.push(unit, WatBoxTemHi=148, WatBoxTemLo=2, WatBoxTemSet=55)
    await settle(hass, cloud)
    tank = hass.states.get(TANK1)
    assert (tank.attributes["current_temperature"], tank.attributes["temperature"]) == (48.2, 55)


@pytest.mark.parametrize(
    ("domain", "service", "entity", "name"),
    [
        ("water_heater", "set_temperature", TANK1, "temperature"),
        ("number", "set_value", "number.heat_pump_dhw_target", "value"),
    ],
)
async def test_series1_hot_water_up_to_80(
    hass: HomeAssistant, cloud, series1, domain: str, service: str, entity: str, name: str
) -> None:
    unit = await series1()
    await call(hass, domain, service, entity, **{name: 80})
    assert unit.commands == [{"WatBoxTemSet": 80}]
    unit.forget()
    with pytest.raises((HomeAssistantError, ServiceValidationError)):
        await call(hass, domain, service, entity, **{name: 81})
    assert unit.commands == []


async def test_series7_hot_water_stays_at_60(hass: HomeAssistant, cloud, series7: FakeUnit) -> None:
    with pytest.raises((HomeAssistantError, ServiceValidationError)):
        await call(hass, "water_heater", "set_temperature", TANK7, temperature=61)
    assert series7.commands == []


async def test_series1_cop(hass: HomeAssistant, cloud, series1) -> None:
    """The unit reports it in hundredths: 410 while heating was a COP of 4.1 (#75)."""
    unit = await series1(**ZONES_ON, RealtimeCOP=410)
    sensor = "sensor.heat_pump_cop"
    assert er.async_get(hass).async_get(sensor).unique_id == "aa0000000005_versati_realtime_cop"
    assert hass.states.get(sensor).state == "4.1"
    assert "unit_of_measurement" not in hass.states.get(sensor).attributes

    await cloud.push(unit, RealtimeCOP=395)
    await settle(hass, cloud)
    assert hass.states.get(sensor).state == "3.95"

    # Idle, as Gree+ shows it.
    await cloud.push(unit, **ZONES_OFF, RealtimeCOP=0)
    await settle(hass, cloud)
    assert hass.states.get(sensor).state == "0.0"


async def test_series1_energy_today(hass: HomeAssistant, cloud, series1) -> None:
    """Tenths of a kWh, as Gree+ adds them up (#75); a counter that restarts daily."""
    unit = await series1(EleToday=12)
    sensor = "sensor.heat_pump_energy_today"
    assert er.async_get(hass).async_get(sensor).unique_id == "aa0000000005_versati_energy_today"
    shown = hass.states.get(sensor)
    assert shown.state == "1.2"
    assert shown.attributes["unit_of_measurement"] == "kWh"
    assert shown.attributes["device_class"] == "energy"
    assert shown.attributes["state_class"] == "total_increasing"

    await cloud.push(unit, EleToday=150)
    await settle(hass, cloud)
    assert hass.states.get(sensor).state == "15.0"

    await cloud.push(unit, EleToday=0)
    await settle(hass, cloud)
    assert hass.states.get(sensor).state == "0.0"


async def test_series1_energy_today_from_month_arrays(
    hass: HomeAssistant, cloud, series1, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Use the local day of an observed Versati 9300 monthly report."""
    # Energy arrays recorded on a series 1 unit and checked against Gree+.
    november = [
        57, 0, 0, 0, 0, 0, 0, 0, 0, 314, 477, 77, 37, 25, 47,
        16, 51, 15, 25, 33, 19, 28, 42, 31, 20, 44, 16, 28, 51, 53,
    ]
    december = [343, 227] + [0] * 29
    local_zone = ZoneInfo("Europe/Athens")
    local_time = datetime(2026, 11, 15, 1, tzinfo=local_zone)
    monkeypatch.setattr(sensor_platform, "now", lambda: local_time)

    unit = await series1(EleToday=None, EleNov=november)
    sensor = "sensor.heat_pump_energy_today"
    assert hass.states.get(sensor).state == "4.7"
    assert er.async_get(hass).async_get(sensor).unique_id == "aa0000000005_versati_energy_today"

    local_time = datetime(2026, 12, 1, 1, tzinfo=local_zone)
    await cloud.push(unit, EleDec=december)
    await settle(hass, cloud)
    assert hass.states.get(sensor).state == "34.3"

    await cloud.push(unit, EleToday=0)
    await settle(hass, cloud)
    assert hass.states.get(sensor).state == "0.0"


async def test_series1_energy_today_ignores_placeholder_month_array(
    hass: HomeAssistant, cloud, series1, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A zero-filled monthly array alone does not establish energy support."""
    monkeypatch.setattr(
        sensor_platform, "now",
        lambda: datetime(2026, 12, 1, tzinfo=ZoneInfo("Europe/Athens")),
    )
    unit = await series1(EleToday=None, EleDec=[0] * 31)
    sensor = "sensor.heat_pump_energy_today"
    assert hass.states.get(sensor) is None

    await cloud.push(unit, EleDec=[343, 227])
    await settle(hass, cloud)
    assert hass.states.get(sensor) is None

    await cloud.push(unit, EleDec=[343, 227] + [0] * 29)
    await settle(hass, cloud)
    assert hass.states.get(sensor).state == "34.3"


async def test_series1_weather_dependent_target(hass: HomeAssistant, cloud, series1) -> None:
    """The unit reports 40 as WDTemSet (#75); shown, never written."""
    unit = await series1()
    sensor = "sensor.heat_pump_weather_dependent_target"
    assert er.async_get(hass).async_get(sensor).unique_id == "aa0000000005_versati_WDTemSet"
    shown = hass.states.get(sensor)
    assert float(shown.state) == 40
    assert shown.attributes["unit_of_measurement"] == "°C"
    assert shown.attributes["device_class"] == "temperature"

    await cloud.push(unit, WDTemSet=35)
    await settle(hass, cloud)
    assert float(hass.states.get(sensor).state) == 35
    assert unit.commands == []
    # The mode has a switch; the target itself has no control.
    assert [entity for entity in hass.states.async_entity_ids() if "weather" in entity and entity != sensor] == [
        "switch.heat_pump_weather_dependent_mode"
    ]


async def test_series1_weather_dependent_target_only_while_that_mode_is_on(
    hass: HomeAssistant, cloud, series1
) -> None:
    """Switched off, the unit repeats the manual target under that name (#75)."""
    unit = await series1()
    sensor = "sensor.heat_pump_weather_dependent_target"
    await cloud.push(unit, SvSt=0, WDTemSet=21)
    await settle(hass, cloud)
    assert hass.states.get(sensor).state == "unknown"

    await cloud.push(unit, SvSt=1, WDTemSet=38)
    await settle(hass, cloud)
    assert float(hass.states.get(sensor).state) == 38


async def test_series1_function_switches(hass: HomeAssistant, cloud, series1) -> None:
    """Silence, Compensation mode, Disinfect and Rapid of Gree+ (#75)."""
    unit = await series1(Mod=4)
    registry = er.async_get(hass)
    assert {entity: registry.async_get(entity).unique_id for entity in FUNCTIONS1} == {
        "switch.heat_pump_quiet_mode": "aa0000000005_versati_quiet",
        "switch.heat_pump_weather_dependent_mode": "aa0000000005_versati_weather_dependent",
        "switch.heat_pump_disinfection": "aa0000000005_versati_disinfection",
        "switch.heat_pump_fast_hot_water": "aa0000000005_versati_fast_hot_water",
    }
    assert {entity: hass.states.get(entity).state for entity in FUNCTIONS1} == {
        "switch.heat_pump_quiet_mode": "off",
        "switch.heat_pump_weather_dependent_mode": "on",
        "switch.heat_pump_disinfection": "off",
        "switch.heat_pump_fast_hot_water": "off",
    }

    # Switched in the app or at the unit.
    await cloud.push(unit, Quiet=1, SvSt=0, SwDisFct=1, FastHtWter=1)
    await settle(hass, cloud)
    assert {hass.states.get(entity).state for entity in FUNCTIONS1} == {"on", "off"}
    assert hass.states.get("switch.heat_pump_weather_dependent_mode").state == "off"
    assert unit.commands == []

    # From here: one command each, nothing else written along.
    for entity, key in FUNCTIONS1.items():
        unit.forget()
        await call(hass, "switch", "turn_off" if key != "SvSt" else "turn_on", entity)
        assert unit.commands == [{key: 0 if key != "SvSt" else 1}]
    assert {entity: hass.states.get(entity).state for entity in FUNCTIONS1} == {
        "switch.heat_pump_quiet_mode": "off",
        "switch.heat_pump_weather_dependent_mode": "on",
        "switch.heat_pump_disinfection": "off",
        "switch.heat_pump_fast_hot_water": "off",
    }
    assert hass.states.get(POWER1).state == "off"


async def test_series1_function_switch_the_unit_did_not_apply_is_an_error(
    hass: HomeAssistant, cloud, series1
) -> None:
    """Acknowledged and not applied: an error, the switch stays, one write."""
    unit = await series1(Mod=2)
    unit.refuses = {"FastHtWter"}
    with pytest.raises(HomeAssistantError, match="the applied value could not be confirmed"):
        await call(hass, "switch", "turn_on", "switch.heat_pump_fast_hot_water")
    assert unit.commands == [{"FastHtWter": 1}]
    assert hass.states.get("switch.heat_pump_fast_hot_water").state == "off"


@pytest.mark.parametrize(
    ("mode", "rapid", "compensation"),
    [
        (1, "unavailable", "on"),  # Heat
        (2, "off", "unavailable"),  # Hot water
        (3, "off", "on"),  # Cool + hot water
        (4, "off", "on"),  # Heat + hot water
        (5, "unavailable", "on"),  # Cool
    ],
)
async def test_series1_function_switches_follow_the_mode(
    hass: HomeAssistant, cloud, series1, mode: int, rapid: str, compensation: str
) -> None:
    """Gree+ greys Rapid out without hot water in the mode, and Compensation
    mode in Hot water mode (#75). The other two are always offered."""
    await series1(Mod=mode)
    assert {entity: hass.states.get(entity).state for entity in FUNCTIONS1} == {
        "switch.heat_pump_quiet_mode": "off",
        "switch.heat_pump_weather_dependent_mode": compensation,
        "switch.heat_pump_disinfection": "off",
        "switch.heat_pump_fast_hot_water": rapid,
    }


async def test_series1_function_switch_comes_and_goes_with_the_mode(
    hass: HomeAssistant, cloud, series1
) -> None:
    unit = await series1(Mod=1, FastHtWter=1)
    rapid = "switch.heat_pump_fast_hot_water"
    assert hass.states.get(rapid).state == "unavailable"

    # Nothing is written to a function the mode does not offer.
    await call(hass, "switch", "turn_off", rapid)
    assert unit.commands == []

    await cloud.push(unit, Mod=2)
    await settle(hass, cloud)
    assert hass.states.get(rapid).state == "on"
    await call(hass, "switch", "turn_off", rapid)
    assert unit.commands == [{"FastHtWter": 0}]


async def test_series1_function_switches_with_a_mode_the_integration_does_not_know(
    hass: HomeAssistant, cloud, series1
) -> None:
    await series1(Mod=9)
    assert {hass.states.get(entity).state for entity in FUNCTIONS1} == {"on", "off"}


async def test_series1_function_switch_only_for_a_flag_the_unit_reports(
    hass: HomeAssistant, cloud, setup_integration
) -> None:
    unit = cloud.add("versati_series1", state={"Quiet": 2})
    del unit.state["FastHtWter"]
    await setup_integration()
    await settle(hass, cloud)
    assert sorted(hass.states.async_entity_ids("switch")) == [
        "switch.heat_pump_disinfection",
        POWER1,
        "switch.heat_pump_weather_dependent_mode",
    ]


async def test_series7_has_no_function_switches(
    hass: HomeAssistant, cloud, setup_integration
) -> None:
    """Also when its first state is one it sent by itself, flags included."""
    unit = cloud.add("versati_series7", answers_status=False)
    assert {"Quiet", "FastHtWter"} <= set(unit.state)
    await setup_integration()
    await cloud.push(unit)
    await settle(hass, cloud)
    assert hass.states.async_entity_ids("switch") == [POWER7]


async def test_no_cop_energy_or_weather_sensor_on_a_unit_that_does_not_report_them(
    hass: HomeAssistant, cloud, series7: FakeUnit
) -> None:
    """They are not asked for either: the status request stays as it was."""
    sensors = hass.states.async_entity_ids("sensor")
    assert not any("cop" in entity or "energy" in entity or "weather" in entity for entity in sensors)
    assert not any("WDTemSet" in request for request in series7.status_requests)


async def test_series1_heating_from_hot_water_only(hass: HomeAssistant, cloud, series1) -> None:
    unit = await series1(Mod=2)
    await call(hass, "climate", "set_hvac_mode", ROOM1, hvac_mode="heat")
    assert unit.commands == [{"Mod": 4}, ZONES_ON]
    assert hass.states.get(ROOM1).state == "heat"


async def test_series1_a_room_target_above_the_limit_is_never_sent(
    hass: HomeAssistant, cloud, series1
) -> None:
    unit = await series1()
    with pytest.raises((ServiceValidationError, HomeAssistantError)):
        await call(hass, "climate", "set_temperature", ROOM1, temperature=35)
    assert unit.commands == []


async def test_series1_without_a_room_sensor_has_no_room_thermostat(
    hass: HomeAssistant, cloud, series1
) -> None:
    """It appears, once, when the sensor starts reporting."""
    unit = await series1(RmoHomTemHi=100, RmoHomTemLo=0)
    assert hass.states.get(WATER1) is not None
    assert hass.states.get(ROOM1) is None

    await cloud.push(unit, RmoHomTemHi=121, RmoHomTemLo=5)
    await settle(hass, cloud)
    assert hass.states.get(ROOM1).attributes["current_temperature"] == 21.5

    await cloud.push(unit, RmoHomTemHi=121, RmoHomTemLo=7)
    await settle(hass, cloud)
    assert hass.states.get(ROOM1).attributes["current_temperature"] == 21.7
    assert hass.states.async_entity_ids("climate") == sorted([WATER1, ROOM1])


async def test_series1_changes_made_elsewhere_show_at_once(
    hass: HomeAssistant, cloud, series1
) -> None:
    """A report needs no poll."""
    unit = await series1()
    await cloud.push(unit, **ZONES_ON, WatBoxTemSet=55)
    await settle(hass, cloud)
    assert hass.states.get(POWER1).state == "on"
    assert hass.states.get("number.heat_pump_dhw_target").state == "55.0"


async def test_series1_stays_available_between_reports(
    hass: HomeAssistant, cloud, series1, poll
) -> None:
    """Unanswered polls are how this series works, not an outage."""
    await series1()
    for _ in range(5):
        await poll()
    assert hass.states.get(WATER1).state == "off"
    assert hass.states.get("sensor.heat_pump_dhw_temperature").state == "54.8"


async def test_series1_half_a_temperature_is_no_temperature(
    hass: HomeAssistant, cloud, series1
) -> None:
    """Whole degrees and tenths from different reports are never put together."""
    unit = await series1()
    sensor = "sensor.heat_pump_water_outlet_temperature"
    assert hass.states.get(sensor).state == "22.8"

    without_tenths = [key for key in unit.state if key != "AllOutWatTemLo"]
    await cloud.push(unit, keys=without_tenths, AllOutWatTemHi=130)
    await settle(hass, cloud)
    assert hass.states.get(sensor).state == "unknown"

    await cloud.push(unit, AllOutWatTemLo=4)
    await settle(hass, cloud)
    assert hass.states.get(sensor).state == "30.4"


async def test_series7_without_usable_setpoints_gets_no_entities(
    hass: HomeAssistant, cloud, setup_integration, poll, caplog: pytest.LogCaptureFixture
) -> None:
    """Nothing is created from a state that does not show what the unit is."""
    unit = cloud.add("versati_series7", state={"HeHomTemSet": 0, "WatBoxTemSet": 0})
    await setup_integration()
    await poll()
    assert hass.states.async_all() == []
    assert caplog.text.count("the heat-pump profile cannot be recognized") == 1

    unit.state.update(HeHomTemSet=21, WatBoxTemSet=50)
    await poll()
    assert hass.states.get(WATER7) is not None



async def test_calendar_report_diagnostics(
    hass: HomeAssistant, cloud, series1, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A Versati IV calendar push updates diagnostics without changing the meter."""
    monkeypatch.setattr(
        sensor_platform, "now",
        lambda: datetime(2026, 12, 1, tzinfo=ZoneInfo("Europe/Athens")),
    )
    december = [343, 227] + [0] * 29  # Calendar report from #105.
    unit = await series1(
        EleToday=None, EleDec=december, Quiet=0, header="private", host="private",
    )
    sensor = "sensor.heat_pump_energy_today"
    report = hass.states.get(sensor).attributes["versati_report"]
    assert report["fields"]["EleDec"] == december
    assert report["fields"]["header"] == report["fields"]["host"] == "[redacted]"
    assert "private" not in str(report)
    assert report["changed"] == {}
    assert datetime.fromisoformat(report["received"]).utcoffset().total_seconds() == 0

    await cloud.push(unit, Quiet=1)
    await settle(hass, cloud)
    changed = hass.states.get(sensor).attributes["versati_report"]
    assert changed["fields"]["Quiet"] == 1
    assert changed["changed"] == {"Quiet": changed["received"]}
    assert report["fields"]["Quiet"] == 0

    # A delta cannot refresh the timestamp of a calendar message.
    await cloud.push(unit, keys=["Pow", "Quiet"], Quiet=0)
    await settle(hass, cloud)
    assert hass.states.get(sensor).attributes["versati_report"] == changed
    assert hass.states.get(sensor).state == "34.3"
    assert unit.commands == []
    assert "versati_report" in sensor_platform.GreeCloudSensor._unrecorded_attributes


async def test_no_calendar_report_on_other_series1_units(
    hass: HomeAssistant, cloud, series1
) -> None:
    """The Versati 5 in #75 supplies EleToday and RealtimeCOP directly."""
    await series1()
    assert "versati_report" not in hass.states.get("sensor.heat_pump_energy_today").attributes
