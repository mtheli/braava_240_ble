"""Sensor platform for the iRobot Braava 240 BLE integration.

Exposes:
  - Battery percentage sensor
  - Robot state sensor (idle / cleaning / error)
  - Pad type sensor (which cleaning pad is attached)
  - Lifetime statistics (total missions, cleaning time, etc.)
  - Last mission: end, duration and area
"""

import logging
from datetime import datetime

from homeassistant.components import bluetooth
from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.const import PERCENTAGE, UnitOfArea, UnitOfTime
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, MISSION_STATUS_MAP, PAD_TYPE_MAP
from .helpers import device_info
from .missions import describe, ended_at, last_mission, result_of

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(hass, entry, async_add_entities):
    """Set up Braava 240 sensors from a config entry."""
    coordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([
        BraavaStateSensor(coordinator),
        BraavaBatterySensor(coordinator),
        BraavaPadTypeSensor(coordinator),
        BraavaTotalMissionsSensor(coordinator),
        BraavaSuccessfulMissionsSensor(coordinator),
        BraavaFailedMissionsSensor(coordinator),
        BraavaTotalCleaningTimeSensor(coordinator),
        BraavaAverageMissionTimeSensor(coordinator),
        BraavaLastCleanEndSensor(coordinator),
        BraavaLastMissionDurationSensor(coordinator),
        BraavaLastMissionAreaSensor(coordinator),
        BraavaLastMissionResultSensor(coordinator),
    ])


# ── Base ───────────────────────────────────────────────────────────────────────

class _BraavaSensorBase(CoordinatorEntity, SensorEntity):
    """Base class for Braava 240 sensors."""

    _attr_has_entity_name = True

    def __init__(self, coordinator, translation_key: str, data_key: str) -> None:
        super().__init__(coordinator)
        self._data_key = data_key
        self._attr_unique_id = f"{coordinator.address}_{data_key}"
        self._attr_translation_key = translation_key
        self._attr_device_info = device_info(
            coordinator.address,
            sw_version=coordinator.sw_version,
            hw_version=coordinator.hw_version,
            serial_number=coordinator.serial_number,
        )

    @property
    def available(self) -> bool:
        """Available once a value is known, live or stored.

        The robot is off between missions (its battery is charged outside
        the robot), so the last known value stays on show then, like core
        does for sleepy Bluetooth devices. Live connectivity has its own
        binary sensor.
        """
        if self.native_value is not None:
            return True
        return self._reachable()

    def _reachable(self) -> bool:
        """True while connected or in BLE range (advertising).

        The robot stops advertising while a GATT connection is up, so HA
        drops its last advertisement after a few minutes – checking only
        the advertisement would mark every sensor unavailable mid-mission.
        """
        if self.coordinator._connected:
            return True
        svc = bluetooth.async_last_service_info(
            self.hass, self.coordinator.address, connectable=True
        )
        return svc is not None

    @property
    def native_value(self):
        if self.coordinator.data:
            return self.coordinator.data.get(self._data_key)
        return None


# ── Concrete sensors ───────────────────────────────────────────────────────────

class BraavaStateSensor(_BraavaSensorBase):
    """Enum sensor showing the robot cleaning state."""

    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = ["idle", "cleaning", "error"]
    _attr_icon = "mdi:robot-vacuum"

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "robot_state", "robot_state_str")

    @property
    def available(self) -> bool:
        """Live state: only known while connected, like the vacuum entity."""
        return self.coordinator._connected

    @property
    def icon(self) -> str:
        state = self.native_value
        if state == "cleaning":
            return "mdi:robot-vacuum"
        if state == "error":
            return "mdi:robot-vacuum-alert"
        return "mdi:robot-vacuum-off"


class BraavaBatterySensor(_BraavaSensorBase):
    """Battery percentage sensor."""

    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_device_class = SensorDeviceClass.BATTERY
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "battery", "battery_level")


class BraavaPadTypeSensor(_BraavaSensorBase):
    """Enum sensor showing the attached cleaning pad type."""

    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = list(dict.fromkeys(PAD_TYPE_MAP.values()))
    _attr_icon = "mdi:spray-bottle"

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "pad_type", "pad_type_str")

    @property
    def icon(self) -> str:
        pad = self.native_value
        if pad and "wet" in pad:
            return "mdi:water"
        if pad and "dry" in pad:
            return "mdi:broom"
        if pad == "no_pad":
            return "mdi:close-circle-outline"
        return "mdi:spray-bottle"


# ── Lifetime statistics (from GET_BBK_DATA) ──────────────────────────────────

class BraavaTotalMissionsSensor(_BraavaSensorBase):
    """Total number of missions started."""

    _attr_icon = "mdi:counter"
    _attr_state_class = SensorStateClass.TOTAL_INCREASING
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "total_missions", "total_missions")


class BraavaSuccessfulMissionsSensor(_BraavaSensorBase):
    """Total number of successfully completed missions."""

    _attr_icon = "mdi:check-circle"
    _attr_state_class = SensorStateClass.TOTAL_INCREASING
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "successful_missions", "successful_missions")


class BraavaFailedMissionsSensor(_BraavaSensorBase):
    """Total number of failed missions."""

    _attr_icon = "mdi:alert-circle"
    _attr_state_class = SensorStateClass.TOTAL_INCREASING
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "failed_missions", "failed_missions")


class BraavaTotalCleaningTimeSensor(_BraavaSensorBase):
    """Total cleaning time in hours."""

    _attr_icon = "mdi:clock-outline"
    _attr_device_class = SensorDeviceClass.DURATION
    _attr_state_class = SensorStateClass.TOTAL_INCREASING
    _attr_native_unit_of_measurement = UnitOfTime.HOURS
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "total_cleaning_time", "total_cleaning_hours")


class BraavaAverageMissionTimeSensor(_BraavaSensorBase):
    """Average mission duration in minutes."""

    _attr_icon = "mdi:timer-outline"
    _attr_device_class = SensorDeviceClass.DURATION
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = UnitOfTime.MINUTES
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "average_mission_time", "average_mission_minutes")


# ── Last mission (from GET_APP_DATA) ─────────────────────────────────────────

class _BraavaLastMissionSensor(_BraavaSensorBase):
    """Base class: every value comes from the same mission."""

    def __init__(self, coordinator, key: str) -> None:
        super().__init__(coordinator, key, key)

    @property
    def _mission(self) -> dict | None:
        return last_mission((self.coordinator.data or {}).get("missions"))


class BraavaLastCleanEndSensor(_BraavaLastMissionSensor):
    """End of the last mission, unknown when it was not seen.

    Carries the details of the mission, so that an automation gets all of
    them with one state change.
    """

    _attr_icon = "mdi:calendar-check"
    _attr_device_class = SensorDeviceClass.TIMESTAMP

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "last_clean_end")

    @property
    def native_value(self) -> datetime | None:
        return ended_at(mission) if (mission := self._mission) else None

    @property
    def extra_state_attributes(self) -> dict:
        return describe(mission) if (mission := self._mission) else {}


class BraavaLastMissionDurationSensor(_BraavaLastMissionSensor):
    """Duration of the last mission in minutes."""

    _attr_icon = "mdi:timer-outline"
    _attr_device_class = SensorDeviceClass.DURATION
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = UnitOfTime.MINUTES

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "last_mission_duration")

    @property
    def native_value(self) -> int | None:
        return mission["minutes"] if (mission := self._mission) else None


class BraavaLastMissionAreaSensor(_BraavaLastMissionSensor):
    """Area of the last mission. The robot reports whole square feet."""

    _attr_icon = "mdi:floor-plan"
    _attr_device_class = SensorDeviceClass.AREA
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = UnitOfArea.SQUARE_FEET
    _attr_suggested_display_precision = 1

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "last_mission_area")

    @property
    def native_value(self) -> int | None:
        return mission["area"] if (mission := self._mission) else None


class BraavaLastMissionResultSensor(_BraavaLastMissionSensor):
    """How the last mission ended."""

    _attr_icon = "mdi:flag-checkered"
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = list(MISSION_STATUS_MAP.values())

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "last_mission_result")

    @property
    def native_value(self) -> str | None:
        return result_of(mission) if (mission := self._mission) else None
