"""The Gree Climate Cloud integration."""

from __future__ import annotations

import asyncio
import logging

import aiohttp
from greeclimate_davo22.cloud_api import GreeCloudApi
from greeclimate_davo22.cloud_gateway import GreeCloudGateway
from greeclimate_davo22.mqtt_client import GreeMqttClient

from homeassistant.const import CONF_PASSWORD, CONF_USERNAME, Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryNotReady

from .const import CONF_SERVER, DOMAIN, GREE_MQTT_SERVERS, REGION_ALIASES
from .coordinator import (
    CloudDiscoveryService,
    GreeCloudConfigEntry,
    GreeCloudRuntimeData,
)

from .panel import async_watch_panel

_LOGGER = logging.getLogger(__name__)

PLATFORMS = [
    Platform.BINARY_SENSOR,
    Platform.CLIMATE,
    Platform.SELECT,
    Platform.SENSOR,
    Platform.SWITCH,
    Platform.WATER_HEATER,
    Platform.NUMBER,
]

# Substrings that identify an MQTT "not connected" error from paho / aiomqtt.
_MQTT_DISCONNECTED_MARKERS = ("code:4", "not currently connected", "not connected")


async def async_reconnect_mqtt(hass: HomeAssistant, entry: GreeCloudConfigEntry) -> bool:
    """Re-establish the MQTT connection after a broker disconnect.

    Returns True if the reconnect succeeded, False otherwise.
    Acquires the per-entry lock so that concurrent poll cycles don't each
    try to reconnect simultaneously.
    """
    runtime = entry.runtime_data
    lock = runtime.mqtt_reconnect_lock

    if lock.locked():
        # Another coroutine is already reconnecting — wait for it to finish,
        # then return (the client will already be fresh).
        async with lock:
            pass
        return runtime.mqtt_client.is_connected

    async with lock:
        _LOGGER.warning("MQTT disconnected — attempting to reconnect")

        old_client = runtime.mqtt_client
        mqtt_server = GREE_MQTT_SERVERS.get(_region(entry), "mqtt-eu.gree.com")

        try:
            # Re-login to get a fresh token (tokens can expire).
            credentials = await runtime.cloud_api.login()

            new_client = GreeMqttClient(
                credentials.user_id,
                credentials.token,
                server=mqtt_server,
            )
            await new_client.connect()
        except Exception as err:
            _LOGGER.error("MQTT reconnect failed during connect: %s", err)
            return False

        # Swap the client reference on every device and re-subscribe.
        for coordinator in runtime.coordinators:
            device = coordinator.device
            if not device.uses_mqtt:
                # Gateway devices never touch the broker.
                continue
            try:
                # Remove the old handler registered against the old client.
                old_client.remove_message_handler(device._handle_mqtt_message)
            except Exception:
                pass
            device._mqtt_client = new_client
            new_client.add_message_handler(device._handle_mqtt_message)
            try:
                # bind() re-subscribes to response/status/connect topics.
                await device.bind()
            except Exception as err:
                _LOGGER.warning(
                    "Failed to re-bind device %s after reconnect: %s",
                    device.device_info.name,
                    err,
                )

        runtime.mqtt_client = new_client

        # Best-effort cleanup of the old client.
        try:
            await old_client.disconnect()
        except Exception:
            pass

        _LOGGER.info("MQTT reconnect successful")
        return True


def _region(entry: GreeCloudConfigEntry) -> str:
    """Return the entry's region with legacy names resolved (#34)."""
    return REGION_ALIASES.get(entry.data[CONF_SERVER], entry.data[CONF_SERVER])


async def async_setup_entry(hass: HomeAssistant, entry: GreeCloudConfigEntry) -> bool:
    """Set up Gree Climate Cloud from a config entry."""
    _LOGGER.info("Setting up Gree Climate Cloud integration")

    try:
        # Create Cloud API client
        region = _region(entry)
        if region != entry.data[CONF_SERVER]:
            _LOGGER.info(
                "Region '%s' is served by '%s'; using its hosts",
                entry.data[CONF_SERVER],
                region,
            )
        api = GreeCloudApi.for_server(
            region,
            entry.data[CONF_USERNAME],
            entry.data[CONF_PASSWORD],
        )

        # Login to cloud
        _LOGGER.debug("Logging in to Gree Cloud")
        try:
            credentials = await api.login()
        except (aiohttp.ClientError, asyncio.TimeoutError) as err:
            await api.close()
            raise ConfigEntryNotReady(f"Gree cloud not reachable: {err}") from err

        # Create MQTT client
        _LOGGER.debug("Connecting to Gree MQTT broker")
        mqtt_server = GREE_MQTT_SERVERS.get(region, "mqtt-eu.gree.com")
        if region not in GREE_MQTT_SERVERS:
            _LOGGER.warning(
                "Unknown server region '%s', falling back to Europe MQTT server",
                region,
            )
        mqtt_client = GreeMqttClient(credentials.user_id, credentials.token, server=mqtt_server)
        # The login just succeeded, so a refusal here ("bad user name or
        # password" included) is the cloud's trouble of the moment. Home
        # Assistant tries again by itself instead of leaving the entry failed
        # until somebody reloads it.
        try:
            await mqtt_client.connect()
        except Exception as err:
            await api.close()
            raise ConfigEntryNotReady(
                f"Gree MQTT broker refused the connection: {err}"
            ) from err

        # Legacy gateway for modules with protocol < 3.2, which never join
        # the MQTT broker (see README, "Older Wi-Fi modules").
        gateway = GreeCloudGateway(api)

        # Store runtime data
        entry.runtime_data = GreeCloudRuntimeData(
            cloud_api=api,
            mqtt_client=mqtt_client,
            coordinators=[],
            gateway=gateway,
        )

        # Discover and setup devices
        # Setup platforms first; devices are announced to them as they come.
        await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

        # Discover and bind the devices in the background. Binding a unit can
        # take tens of seconds (transport and addressing probes on commercial
        # controllers, #6); done inline it pushed the entry setup past Home
        # Assistant's limit and the whole integration got cancelled.
        async_watch_panel(hass, entry)
        discovery = CloudDiscoveryService(hass, entry, api)
        entry.async_create_background_task(
            hass,
            discovery.discover_devices(mqtt_client, gateway),
            name=f"{DOMAIN} discovery",
        )

        # Options (external temperature sensors) apply on reload.
        entry.async_on_unload(entry.add_update_listener(_async_update_listener))

        return True

    except ConfigEntryNotReady:
        raise
    except Exception as err:
        _LOGGER.exception("Failed to setup Gree Climate Cloud: %s", err)
        return False


async def _async_update_listener(hass: HomeAssistant, entry: GreeCloudConfigEntry) -> None:
    """Reload the entry when its options change."""
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: GreeCloudConfigEntry) -> bool:
    """Unload a config entry."""
    _LOGGER.info("Unloading Gree Climate Cloud integration")

    # Unload platforms
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)

    if unload_ok:
        # Close all devices
        for coordinator in entry.runtime_data.coordinators:
            try:
                await coordinator.device.close()
            except Exception as err:
                _LOGGER.warning("Error closing device: %s", err)

        # Disconnect MQTT client
        try:
            await entry.runtime_data.mqtt_client.disconnect()
        except Exception as err:
            _LOGGER.warning("Error disconnecting MQTT client: %s", err)

        # Close API session
        try:
            await entry.runtime_data.cloud_api.close()
        except Exception as err:
            _LOGGER.warning("Error closing API session: %s", err)

    return unload_ok
