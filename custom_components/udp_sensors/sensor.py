"""Sensor entities for UDP Sensors."""

from __future__ import annotations

from datetime import datetime, timedelta

from homeassistant.components.sensor import (
    RestoreSensor,
    SensorDeviceClass,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import PERCENTAGE, UnitOfTemperature
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.event import async_call_later

from .const import CONF_TIMEOUT, DEFAULT_TIMEOUT, DOMAIN
from .parser import Reading

DESCRIPTIONS = (
    SensorEntityDescription(
        key="temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
    ),
    SensorEntityDescription(
        key="humidity",
        device_class=SensorDeviceClass.HUMIDITY,
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add known sensors, then new ones as they send their first packet."""
    timeout = timedelta(minutes=entry.data.get(CONF_TIMEOUT, DEFAULT_TIMEOUT))
    known: set[str] = set()

    @callback
    def add(sensor_id: str, reading: Reading | None = None) -> None:
        known.add(sensor_id)
        async_add_entities(
            UdpSensor(sensor_id, desc, timeout, reading) for desc in DESCRIPTIONS
        )

    @callback
    def on_reading(reading: Reading) -> None:
        if reading.sensor_id not in known:
            add(reading.sensor_id, reading)

    for device in dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id):
        for domain, sensor_id in device.identifiers:
            if domain == DOMAIN:
                add(sensor_id)

    entry.async_on_unload(async_dispatcher_connect(hass, DOMAIN, on_reading))
    entry.async_on_unload(
        async_dispatcher_connect(hass, f"{DOMAIN}_removed", known.discard)
    )


class UdpSensor(RestoreSensor):
    """One value of one UDP sensor."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(
        self,
        sensor_id: str,
        description: SensorEntityDescription,
        timeout: timedelta,
        reading: Reading | None,
    ) -> None:
        self.entity_description = description
        self._sensor_id = sensor_id
        self._timeout = timeout
        self._cancel_timer = None
        self._attr_unique_id = f"{sensor_id}_{description.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, sensor_id)}, name=f"UDP sensor {sensor_id}"
        )
        self._attr_available = reading is not None
        if reading:
            self._attr_native_value = getattr(reading, description.key)

    async def async_added_to_hass(self) -> None:
        """Restore the last value and listen for packets."""
        await super().async_added_to_hass()
        if self._attr_native_value is None and (
            last := await self.async_get_last_sensor_data()
        ):
            self._attr_native_value = last.native_value
            self._attr_available = last.native_value is not None
        self._start_timer()
        self.async_on_remove(
            async_dispatcher_connect(self.hass, DOMAIN, self._on_reading)
        )
        self.async_on_remove(self._stop_timer)

    @callback
    def _on_reading(self, reading: Reading) -> None:
        if reading.sensor_id != self._sensor_id:
            return
        self._attr_native_value = getattr(reading, self.entity_description.key)
        self._attr_available = True
        self._start_timer()
        self.async_write_ha_state()

    @callback
    def _start_timer(self) -> None:
        self._stop_timer()
        self._cancel_timer = async_call_later(self.hass, self._timeout, self._expired)

    @callback
    def _stop_timer(self) -> None:
        if self._cancel_timer:
            self._cancel_timer()
            self._cancel_timer = None

    @callback
    def _expired(self, _now: datetime) -> None:
        self._cancel_timer = None
        self._attr_available = False
        self.async_write_ha_state()
