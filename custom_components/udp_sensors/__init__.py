"""UDP Sensors: temperature and humidity sensors that send UDP packets."""

from __future__ import annotations

import asyncio
import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_PORT, Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryNotReady
from homeassistant.helpers.device_registry import DeviceEntry
from homeassistant.helpers.dispatcher import async_dispatcher_send

from .const import DOMAIN
from .parser import parse_packet

_LOGGER = logging.getLogger(__name__)
PLATFORMS = [Platform.SENSOR]


class UdpProtocol(asyncio.DatagramProtocol):
    """Receive packets and hand the readings to the sensor platform."""

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass

    @callback
    def datagram_received(self, data: bytes, addr: tuple) -> None:
        try:
            reading = parse_packet(data)
        except ValueError as err:
            _LOGGER.debug("Ignored packet from %s: %r (%s)", addr[0], data[:200], err)
            return
        async_dispatcher_send(self.hass, DOMAIN, reading)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Open the UDP port."""
    # Sensors first, so that no packet arrives before something listens for it
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    port = entry.data[CONF_PORT]
    try:
        transport, _ = await hass.loop.create_datagram_endpoint(
            lambda: UdpProtocol(hass), local_addr=("0.0.0.0", port)
        )
    except OSError as err:
        await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
        raise ConfigEntryNotReady(f"Cannot open UDP port {port}: {err}") from err
    entry.async_on_unload(transport.close)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload; the port is closed by async_on_unload."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_config_entry_device(
    hass: HomeAssistant, entry: ConfigEntry, device: DeviceEntry
) -> bool:
    """Allow deleting a sensor in the UI. It returns if it sends again."""
    for domain, sensor_id in device.identifiers:
        if domain == DOMAIN:
            async_dispatcher_send(hass, f"{DOMAIN}_removed", sensor_id)
    return True
