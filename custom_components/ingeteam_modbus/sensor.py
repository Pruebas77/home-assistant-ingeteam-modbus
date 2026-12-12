"""Sensor platform for the Ingeteam Modbus integration."""
import inspect
import logging
from datetime import timedelta
from typing import Any, Optional

from homeassistant.components.integration.const import METHOD_TRAPEZOIDAL
from homeassistant.components.integration.sensor import IntegrationSensor
from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.const import (
    CONF_HOST,
    CONF_NAME,
    PERCENTAGE,
    UnitOfElectricCurrent,
    UnitOfElectricPotential,
    UnitOfEnergy,
    UnitOfFrequency,
    UnitOfPower,
    UnitOfReactivePower,
    UnitOfTemperature,
    UnitOfTime,
    EntityCategory,
)
from homeassistant.core import callback
from homeassistant.helpers import entity_platform
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.event import async_track_entity_registry_updated_event

from .const import (
    ATTR_MANUFACTURER,
    ATTR_MODEL,
    DIAGNOSTIC_KEYS,
    DISPLAY_PRECISION_BY_KEY,
    DISPLAY_PRECISION_BY_UNIT,
    BATTERY_SENSOR_TYPES,
    DOMAIN,
    ENUM_SENSORS,
    INVERTER_SENSOR_TYPES,
    INVERTER_STATUS_TYPES,
    METER_SENSOR_TYPES,
    PV_FIELD_SENSOR_TYPES,
    TEXT_SENSOR_KEYS,
    TOTAL_INCREASING_KEYS,
)

_LOGGER = logging.getLogger(__name__)

# The integration sensors are forced to update at least this often so that a
# constant power reading keeps accumulating energy.
MAX_SUB_INTERVAL = timedelta(seconds=60)

# Unit code used in const.py -> (native unit, device class)
UNIT_MAP: dict[str, tuple[Optional[str], Optional[SensorDeviceClass]]] = {
    "A": (UnitOfElectricCurrent.AMPERE, SensorDeviceClass.CURRENT),
    "mA": (UnitOfElectricCurrent.MILLIAMPERE, SensorDeviceClass.CURRENT),
    "V": (UnitOfElectricPotential.VOLT, SensorDeviceClass.VOLTAGE),
    "W": (UnitOfPower.WATT, SensorDeviceClass.POWER),
    "Var": (UnitOfReactivePower.VOLT_AMPERE_REACTIVE, SensorDeviceClass.REACTIVE_POWER),
    "kWh": (UnitOfEnergy.KILO_WATT_HOUR, SensorDeviceClass.ENERGY),
    "Hz": (UnitOfFrequency.HERTZ, SensorDeviceClass.FREQUENCY),
    "C": (UnitOfTemperature.CELSIUS, SensorDeviceClass.TEMPERATURE),
    "B": (PERCENTAGE, SensorDeviceClass.BATTERY),
    "%": (PERCENTAGE, None),
    "s": (UnitOfTime.SECONDS, SensorDeviceClass.DURATION),
    "h": (UnitOfTime.HOURS, SensorDeviceClass.DURATION),
    "kOhm": ("kΩ", None),
}


async def async_setup_entry(hass, entry, async_add_entities):
    """Set up the Ingeteam sensors from a config entry."""
    hub_name = entry.data[CONF_NAME]
    hub = entry.runtime_data

    host = entry.data[CONF_HOST]
    device_info = DeviceInfo(
        identifiers={(DOMAIN, hub_name)},
        name=hub_name,
        manufacturer=ATTR_MANUFACTURER,
        model=ATTR_MODEL,
        # The inverter's own web dashboard. IPv6 literals need brackets.
        configuration_url=f"http://[{host}]" if ":" in host else f"http://{host}",
    )

    # Every table is built unconditionally: the register blocks are fixed, so
    # the data is read anyway and hiding the entities would gain nothing.
    sensors = []
    energy_rows = []
    for table in (
        INVERTER_STATUS_TYPES,
        INVERTER_SENSOR_TYPES,
        PV_FIELD_SENSOR_TYPES,
        METER_SENSOR_TYPES,
        BATTERY_SENSOR_TYPES,
    ):
        # A table row is [friendly name, data key, unit code, icon] and, when it
        # has a fifth element, the data key of the power sensor whose value has
        # to be integrated to obtain this (energy) sensor.
        for row in table.values():
            if len(row) > 4:
                energy_rows.append(row)
            else:
                sensors.append(
                    IngeteamSensor(
                        hub_name, hub, device_info, row[0], row[1], row[2], row[3]
                    )
                )

    # The power sensors have to be in the entity registry before the energy
    # sensors can ask for their entity ids, so this addition is awaited.
    await entity_platform.async_get_current_platform().async_add_entities(sensors)

    registry = er.async_get(hass)
    energy_sensors = []
    source_ids = set()
    for name, key, _unit, icon, source_key in energy_rows:
        source_entity = registry.async_get_entity_id(
            "sensor", DOMAIN, f"{hub_name}_{source_key}"
        )
        if source_entity is None:
            _LOGGER.warning(
                "Cannot create %s: its source sensor %s is not registered",
                name,
                source_key,
            )
            continue
        source_ids.add(source_entity)
        energy_sensors.append(
            CalculatedEnergySensor(
                hub,
                name=f"{hub_name} {name}",
                source_entity=source_entity,
                unique_id=f"{hub_name}_{key}",
                device_info=device_info,
                icon=icon,
            )
        )
    async_add_entities(energy_sensors)

    @callback
    def _source_registry_updated(event) -> None:
        """Reload when a source is renamed, to integrate the new entity id."""
        if event.data["action"] == "update" and "old_entity_id" in event.data:
            hass.config_entries.async_schedule_reload(entry.entry_id)

    entry.async_on_unload(
        async_track_entity_registry_updated_event(
            hass, source_ids, _source_registry_updated
        )
    )


class CalculatedEnergySensor(IntegrationSensor):
    """Energy sensor obtained by integrating one of the hub's power sensors."""

    def __init__(
        self,
        hub,
        *,
        name: str | None,
        source_entity: str,
        unique_id: str | None,
        device_info: DeviceInfo | None = None,
        icon: str | None = None,
        integration_method: str = METHOD_TRAPEZOIDAL,
        max_sub_interval: timedelta | None = MAX_SUB_INTERVAL,
    ) -> None:
        """Initialize the integration sensor."""
        kwargs: dict[str, Any] = {
            "integration_method": integration_method,
            "name": name,
            "round_digits": 2,
            "source_entity": source_entity,
            "unique_id": unique_id,
            "device_class": SensorDeviceClass.ENERGY,
            "unit_prefix": "k",
            "unit_time": UnitOfTime.HOURS,
            "max_sub_interval": max_sub_interval,
        }

        # IntegrationSensor is core-internal API and its signature changes
        # between Home Assistant releases: only forward what it accepts.
        params = inspect.signature(IntegrationSensor.__init__).parameters
        if not any(p.kind is inspect.Parameter.VAR_KEYWORD for p in params.values()):
            dropped = [key for key in kwargs if key not in params]
            if dropped:
                _LOGGER.debug("IntegrationSensor does not accept %s, skipping", dropped)
            kwargs = {k: v for k, v in kwargs.items() if k in params}

        super().__init__(**kwargs)

        self._attr_icon = icon or "mdi:chart-histogram"
        if device_info is not None:
            self._attr_device_info = device_info
        self._hub = hub

    @property
    def hub(self):
        """Return the Modbus hub this sensor belongs to."""
        return self._hub


class IngeteamSensor(SensorEntity):
    """Representation of an Ingeteam Modbus sensor."""

    _attr_should_poll = False

    def __init__(self, platform_name, hub, device_info, name, key, unit, icon):
        """Initialize the sensor."""
        self._platform_name = platform_name
        self._hub = hub
        self._key = key
        self._attr_name = f"{platform_name} {name}"
        self._attr_unique_id = f"{platform_name}_{key}"
        self._attr_icon = icon
        self._attr_device_info = device_info

        native_unit, device_class = UNIT_MAP.get(unit, (unit, None))
        self._attr_native_unit_of_measurement = native_unit
        self._attr_device_class = device_class
        self._attr_state_class = self._state_class_for(key, device_class)
        self._attr_suggested_display_precision = DISPLAY_PRECISION_BY_KEY.get(
            key, DISPLAY_PRECISION_BY_UNIT.get(unit)
        )
        if key in DIAGNOSTIC_KEYS:
            self._attr_entity_category = EntityCategory.DIAGNOSTIC
        if key in ENUM_SENSORS:
            self._attr_device_class = SensorDeviceClass.ENUM
            self._attr_options = list(ENUM_SENSORS[key].values())
            # Only used for the state translations: the name set above wins.
            self._attr_translation_key = key

    @staticmethod
    def _state_class_for(key, device_class):
        """Pick a state class that Home Assistant accepts for this device class.

        A textual state must carry none at all, and DEVICE_CLASS_STATE_CLASSES
        rejects MEASUREMENT for the energy device class.
        """
        if key in TEXT_SENSOR_KEYS:
            return None
        if device_class is SensorDeviceClass.ENERGY or key in TOTAL_INCREASING_KEYS:
            return SensorStateClass.TOTAL_INCREASING
        return SensorStateClass.MEASUREMENT

    async def async_added_to_hass(self):
        """Register callbacks."""
        await self._hub.async_add_ingeteam_sensor(self._modbus_data_updated)

    async def async_will_remove_from_hass(self) -> None:
        """Unregister callbacks."""
        await self._hub.async_remove_ingeteam_sensor(self._modbus_data_updated)

    @callback
    def _modbus_data_updated(self):
        self.async_write_ha_state()

    @property
    def available(self) -> bool:
        """Return True while the hub is talking to the inverter."""
        return self._hub.online and self._key in self._hub.data

    @property
    def native_value(self):
        """Return the value of the sensor."""
        return self._hub.data.get(self._key)

    @property
    def extra_state_attributes(self):
        """Return the raw register value behind an enum state."""
        if self._key not in ENUM_SENSORS:
            return None
        return {"code": self._hub.data.get(f"{self._key}_code")}
