"""Versati sidebar lifecycle, device mappings and options."""

from unittest.mock import AsyncMock, Mock

from homeassistant.components import frontend
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er


from .conftest import settle
from .test_config_flow import ACCOUNT, _start

PATH = "gree-versati"


def frontend_ready(hass, monkeypatch):
    """Provide the HA panel registry without starting a web server."""
    hass.config.components.add("frontend")
    http = Mock(async_register_static_paths=AsyncMock())
    monkeypatch.setattr(hass, "http", http, raising=False)
    return http


async def test_new_account_panel_lifecycle(hass: HomeAssistant, cloud, monkeypatch):
    http = frontend_ready(hass, monkeypatch)
    unit = cloud.add("versati_series1", reports_on_request=False)
    flow = await _start(hass)
    entry = (await hass.config_entries.flow.async_configure(flow, ACCOUNT))["result"]
    await settle(hass, cloud)
    assert not frontend.async_panel_exists(hass, PATH)
    await cloud.push(unit)
    await settle(hass, cloud)
    assert frontend.async_panel_exists(hass, PATH)
    assert hass.data[frontend.DATA_PANELS][PATH].config["_panel_custom"]["module_url"].endswith(".js")
    assert await hass.config_entries.async_reload(entry.entry_id)
    await settle(hass, cloud)
    await cloud.push(unit)
    await settle(hass, cloud)
    assert frontend.async_panel_exists(hass, PATH)
    http.async_register_static_paths.assert_awaited_once()
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert not frontend.async_panel_exists(hass, PATH)


async def test_existing_account_opt_in(hass, cloud, setup_integration, monkeypatch):
    frontend_ready(hass, monkeypatch)
    unit = cloud.add("versati_series7")
    entry = await setup_integration()
    assert not frontend.async_panel_exists(hass, PATH)
    flow = await hass.config_entries.options.async_init(entry.entry_id)
    step = await hass.config_entries.options.async_configure(
        flow["flow_id"], {"device": "panel:" + unit.mac}
    )
    assert step["step_id"] == "panel"
    options = dict(enabled=True, advanced=False, language="el", price_source="fixed", price=0.13,
                   indoor=["sensor.room"], outdoor="sensor.garden")
    await hass.config_entries.options.async_configure(step["flow_id"], options)
    await settle(hass, cloud)
    assert entry.options["versati_panels"][unit.mac] == options
    assert frontend.async_panel_exists(hass, PATH)
    flow = await hass.config_entries.options.async_init(entry.entry_id)
    step = await hass.config_entries.options.async_configure(
        flow["flow_id"], {"device": "panel:" + unit.mac}
    )
    await hass.config_entries.options.async_configure(
        step["flow_id"], dict(enabled=False, advanced=True, language="auto", price_source="disabled", price=0.13)
    )
    await settle(hass, cloud)
    assert not frontend.async_panel_exists(hass, PATH)
    assert "price" not in entry.options["versati_panels"][unit.mac]


async def test_leave_other_panels_alone(hass, cloud, setup_integration, config_entry, monkeypatch):
    http = frontend_ready(hass, monkeypatch)
    for path in ("heat-pump", PATH):
        frontend.async_register_built_in_panel(hass, "lovelace", frontend_url_path=path)
    cloud.add("versati_series7")
    hass.config_entries.async_update_entry(config_entry, options={"versati_auto_panel": True})
    entry = await setup_integration()
    assert await hass.config_entries.async_unload(entry.entry_id)
    for path in ("heat-pump", PATH):
        assert hass.data[frontend.DATA_PANELS][path].component_name == "lovelace"
    http.async_register_static_paths.assert_not_awaited()


async def test_ac_only_has_no_panel(hass, cloud, setup_integration, config_entry, monkeypatch):
    http = frontend_ready(hass, monkeypatch)
    cloud.add("split_ac")
    hass.config_entries.async_update_entry(config_entry, options={"versati_auto_panel": True})
    await setup_integration()
    assert not frontend.async_panel_exists(hass, PATH)
    http.async_register_static_paths.assert_not_awaited()


async def test_pump_mappings_respect_registry_and_permissions(
    hass, cloud, setup_integration, config_entry, monkeypatch
):
    from custom_components.gree_cloud.panel import websocket_devices

    frontend_ready(hass, monkeypatch)
    unit = cloud.add("versati_series1")
    cloud.add("versati_series7")
    cloud.add("split_ac")
    hass.config_entries.async_update_entry(config_entry, options={
        "versati_auto_panel": True,
        "versati_panels": {unit.mac: {"indoor": ["sensor.room"], "outdoor": "sensor.out",
                                     "price_source": "entity", "price_entity": "sensor.tariff"}},
    })
    await setup_integration()
    registry = er.async_get(hass)
    registry.async_update_entity("sensor.heat_pump_energy_today", new_entity_id="sensor.renamed")
    await settle(hass, cloud)
    connection = Mock()
    connection.user.permissions.check_entity.side_effect = lambda name, _: name not in {
        "sensor.out", "sensor.heat_pump_cop", "sensor.tariff"
    }
    websocket_devices(hass, connection, {"id": 8})
    devices = connection.send_result.call_args.args[1]
    assert len(devices) == 2
    assert unit.mac not in str(devices)
    pump = next(d for d in devices if "energy_today" in d["entities"])
    assert pump["entities"]["energy_today"] == "sensor.renamed"
    assert "realtime_cop" not in pump["entities"]
    assert pump["indoor"] == ["sensor.room"]
    assert "sensor.out" not in str(devices)
    assert pump["price_entity"] is None
    assert "sensor.tariff" not in str(devices)
    assert all("water_outlet_temperature" in d["entities"] for d in devices)
    connection.user.permissions.check_entity.side_effect = lambda *_: False
    websocket_devices(hass, connection, {"id": 9})
    connection.send_result.assert_called_with(9, [])


async def test_multiple_units_one_panel_and_per_device_opt_out(
    hass, cloud, config_entry, setup_integration, monkeypatch
):
    """Disabling a particular pump does not disable the dashboard for the others."""
    from custom_components.gree_cloud.panel import websocket_devices

    http = frontend_ready(hass, monkeypatch)
    first = cloud.add("versati_series1")
    cloud.add("versati_series7")
    hass.config_entries.async_update_entry(config_entry, options={
        "versati_auto_panel": True, "versati_panels": {first.mac: {"enabled": False}}
    })
    await setup_integration()
    connection = Mock()
    websocket_devices(hass, connection, {"id": 1})
    devices = connection.send_result.call_args.args[1]
    assert len(devices) == 1
    assert devices[0]["name"] == "Versati"
    assert devices[0]["price"] is None
    http.async_register_static_paths.assert_awaited_once()


async def test_panel_registration_failure_keeps_entities(
    hass, cloud, setup_integration, config_entry, monkeypatch, caplog
):
    http = frontend_ready(hass, monkeypatch)
    http.async_register_static_paths.side_effect = RuntimeError("unavailable")
    cloud.add("versati_series7")
    hass.config_entries.async_update_entry(config_entry, options={"versati_auto_panel": True})
    await setup_integration()
    assert "Unable to register the optional Versati panel" in caplog.text
    assert not frontend.async_panel_exists(hass, PATH)
    assert hass.states.get("sensor.versati_water_outlet_temperature").state == "36.2"


async def test_panel_price_options(hass, cloud, setup_integration, monkeypatch):
    from custom_components.gree_cloud.panel import websocket_devices

    frontend_ready(hass, monkeypatch)
    unit = cloud.add("versati_series1")
    entry = await setup_integration()
    flow = await hass.config_entries.options.async_init(entry.entry_id)
    configure = hass.config_entries.options.async_configure
    await configure(flow["flow_id"], {"device": "panel:" + unit.mac})
    for source, field in (("fixed", "price"), ("entity", "price_entity")):
        result = await configure(flow["flow_id"], {"enabled": True, "price_source": source})
        assert field in result["errors"]
    await configure(flow["flow_id"], {
        "enabled": True, "price_source": "entity",
        "price_entity": "input_number.tariff", "price": 0.13,
    })
    await settle(hass, cloud)
    assert "price" not in entry.options["versati_panels"][unit.mac]
    connection = Mock()
    websocket_devices(hass, connection, {"id": 2})
    device = connection.send_result.call_args.args[1][0]
    assert device["price_source"] == "entity"
    assert device["price_entity"] == "input_number.tariff"
    assert device["price"] is None
