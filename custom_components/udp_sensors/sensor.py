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
from homeassistant.const import (
    CONCENTRATION_PARTS_PER_MILLION,
    PERCENTAGE,
    UnitOfTemperature,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.event import async_call_later

from .const import CONF_TIMEOUT, DEFAULT_TIMEOUT, DOMAIN
from .parser import GAS, HEAT_INDEX, HUMIDITY, TEMPERATURE, Reading

DESCRIPTIONS = (
    SensorEntityDescription(
        key=TEMPERATURE,
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
    ),
    SensorEntityDescription(
        key=HUMIDITY,
        device_class=SensorDeviceClass.HUMIDITY,
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
    ),
    SensorEntityDescription(
        key=HEAT_INDEX,
        name="Heat index",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
    ),
    # No device class: "gas" in Home Assistant means a consumed volume
    SensorEntityDescription(
        key=GAS,
        name="Gas",
        icon="mdi:smoke-detector-variant",
        native_unit_of_measurement=CONCENTRATION_PARTS_PER_MILLION,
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
    known: set[str] = set()  # unique IDs, one per value of a sensor

    @callback
    def on_reading(reading: Reading) -> None:
        new = [
            UdpSensor(reading.sensor_id, desc, timeout, reading.values[desc.key])
            for desc in DESCRIPTIONS
            if desc.key in reading.values
            and f"{reading.sensor_id}_{desc.key}" not in known
        ]
        if new:
            known.update(sensor.unique_id for sensor in new)
            async_add_entities(new)

    @callback
    def on_removed(sensor_id: str) -> None:
        known.difference_update(f"{sensor_id}_{desc.key}" for desc in DESCRIPTIONS)

    restored = [
        UdpSensor(item.unique_id.removesuffix(f"_{desc.key}"), desc, timeout)
        for item in er.async_entries_for_config_entry(
            er.async_get(hass), entry.entry_id
        )
        for desc in DESCRIPTIONS
        if item.unique_id.endswith(f"_{desc.key}")
    ]
    known.update(sensor.unique_id for sensor in restored)
    async_add_entities(restored)

    entry.async_on_unload(async_dispatcher_connect(hass, DOMAIN, on_reading))
    entry.async_on_unload(
        async_dispatcher_connect(hass, f"{DOMAIN}_removed", on_removed)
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
        value: float | None = None,
    ) -> None:
        self.entity_description = description
        self._sensor_id = sensor_id
        self._timeout = timeout
        self._cancel_timer = None
        self._attr_unique_id = f"{sensor_id}_{description.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, sensor_id)}, name=f"UDP sensor {sensor_id}"
        )
        self._attr_available = value is not None
        self._attr_native_value = value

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
        key = self.entity_description.key
        if reading.sensor_id != self._sensor_id or key not in reading.values:
            return
        self._attr_native_value = reading.values[key]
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
