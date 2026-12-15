"""One optional, read-only sidebar panel for recognised Versati units."""

from __future__ import annotations

import asyncio
import logging
from pathlib import Path
from typing import Any

from homeassistant.auth.permissions.const import POLICY_READ
from homeassistant.components import frontend, panel_custom, websocket_api
from homeassistant.components.http import StaticPathConfig
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.helpers.dispatcher import async_dispatcher_connect

from .const import CONF_AUTO_PANEL, CONF_PANELS, DISPATCH_DEVICE_DISCOVERED, DOMAIN
from .coordinator import GreeCloudConfigEntry, is_heatpump_device

_LOGGER = logging.getLogger(__name__)
_PATH = "gree-versati"
_MODULE = "/gree_cloud/versati-panel.js"
_DATA = f"{DOMAIN}_panel"


def settings(entry: GreeCloudConfigEntry, mac: str) -> dict[str, Any]:
    """Existing installs opt in. New accounts default to automatic display."""
    saved = entry.options.get(CONF_PANELS, {}).get(mac, {})
    return {
        "enabled": entry.options.get(CONF_AUTO_PANEL, False),
        "language": "auto",
        "advanced": True,
        "price_source": "fixed" if saved.get("price") is not None else "disabled",
        **saved,
    }


@websocket_api.websocket_command({"type": "gree_cloud/versati_devices"})
@callback
def websocket_devices(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    """Resolve current entity IDs server-side. Never send MACs or account data."""
    registry = er.async_get(hass)
    devices = dr.async_get(hass)
    result = []

    def readable(entity_id: str) -> bool:
        return connection.user.permissions.check_entity(entity_id, POLICY_READ)

    for entry in hass.data[_DATA].entries.values():
        for coordinator in entry.runtime_data.coordinators:
            if not is_heatpump_device(coordinator) or coordinator.device_kind != "heatpump":
                continue
            mac = coordinator.device.device_info.mac
            options = settings(entry, mac)
            if not options["enabled"]:
                continue
            device = devices.async_get_device(identifiers={(DOMAIN, mac)})
            if device is None:
                continue
            prefix = f"{mac}_versati_"
            entities = {
                item.unique_id.removeprefix(prefix): item.entity_id
                for item in er.async_entries_for_device(registry, device.id)
                if item.config_entry_id == entry.entry_id
                and item.platform == DOMAIN and item.unique_id.startswith(prefix)
                and item.domain in ("sensor", "binary_sensor", "switch", "select")
                and not item.disabled and readable(item.entity_id)
            }
            if not entities:
                continue
            outdoor = options.get("outdoor")
            source = options["price_source"]
            tariff = options.get("price_entity") if source == "entity" else None
            result.append({
                "id": device.id,
                "name": device.name_by_user or device.name or "Versati",
                "entities": entities,
                "indoor": [eid for eid in options.get("indoor", []) if readable(eid)],
                "outdoor": outdoor if outdoor and readable(outdoor) else None,
                "price_source": source,
                "price": options.get("price") if source == "fixed" else None,
                "price_entity": tariff if tariff and readable(tariff) else None,
                "language": options["language"],
                "advanced": options["advanced"],
            })
    connection.send_result(msg["id"], result)


class _Panel:
    """Static resources live for the HTTP server's lifetime, the panel for its entries."""

    def __init__(self) -> None:
        self.lock = asyncio.Lock()
        self.entries: dict[str, GreeCloudConfigEntry] = {}
        self.registered = False
        self.owned = None

    async def ensure(self, hass: HomeAssistant) -> None:
        async with self.lock:
            if not self.entries or frontend.async_panel_exists(hass, _PATH):
                return
            if not self.registered:
                await hass.http.async_register_static_paths([
                    StaticPathConfig(_MODULE, str(Path(__file__).with_name("versati-panel.js")), False)
                ])
                websocket_api.async_register_command(hass, websocket_devices)
                self.registered = True
            if not self.entries or frontend.async_panel_exists(hass, _PATH):
                return
            await panel_custom.async_register_panel(
                hass, frontend_url_path=_PATH, webcomponent_name="gree-versati-panel",
                sidebar_title="Gree Versati", sidebar_icon="mdi:heat-pump",
                module_url=_MODULE,
            )
            self.owned = hass.data[frontend.DATA_PANELS][_PATH]


@callback
def async_watch_panel(hass: HomeAssistant, entry: GreeCloudConfigEntry) -> None:
    """Wait for discovery, including the first unsolicited series 1 report."""
    if "frontend" not in hass.config.components:
        return
    panel = hass.data.setdefault(_DATA, _Panel())

    async def register() -> None:
        try:
            await panel.ensure(hass)
        except Exception:  # UI failures must never take down the device integration.
            _LOGGER.exception("Unable to register the optional Versati panel")

    @callback
    def discovered(coordinator) -> None:
        if (coordinator.config_entry is not entry or not is_heatpump_device(coordinator)
                or coordinator.device_kind != "heatpump"
                or not settings(entry, coordinator.device.device_info.mac)["enabled"]):
            return
        panel.entries[entry.entry_id] = entry
        entry.async_create_background_task(hass, register(), "Register Versati panel")

    @callback
    def remove() -> None:
        panel.entries.pop(entry.entry_id, None)
        if not panel.entries and panel.owned is not None:
            if hass.data.get(frontend.DATA_PANELS, {}).get(_PATH) is panel.owned:
                frontend.async_remove_panel(hass, _PATH)
            panel.owned = None

    entry.async_on_unload(async_dispatcher_connect(hass, DISPATCH_DEVICE_DISCOVERED, discovered))
    entry.async_on_unload(remove)
