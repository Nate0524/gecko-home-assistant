"""Sensor platform for Gecko."""

import logging
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

from geckolib import GeckoAutomationBase, GeckoErrorSensor, GeckoReminderType
from homeassistant.components.sensor import SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import (
    DOMAIN,
    MODE_NAME_TO_ID,
    SCHEDULE_TYPE_NAME_TO_ID,
    SENSOR,
    SIGNAL_WATERCARE_SCHEDULES_UPDATED,
)
from .entity import GeckoEntity, GeckoEntityBase
from .spa_manager import GeckoSpaManager

_LOGGER = logging.getLogger(__name__)

# The watercare schedules sensor has no single geckolib Observable to .watch(),
# so unlike every other sensor in this module it polls instead of being purely
# push-driven. Schedules change rarely, so a long interval is fine -- and any
# CRUD/refresh service call also pokes it via SIGNAL_WATERCARE_SCHEDULES_UPDATED
# for an immediate update in between polls (see GeckoWatercareSchedulesSensor).
SCAN_INTERVAL = timedelta(minutes=30)

_WATER_CARE_ID_TO_NAME = {v: k for k, v in MODE_NAME_TO_ID.items()}
_SCHEDULE_TYPE_ID_TO_NAME = {v: k for k, v in SCHEDULE_TYPE_NAME_TO_ID.items()}


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Set up sensor platform."""
    spaman: GeckoSpaManager = hass.data[DOMAIN][entry.entry_id]
    sensors: list = []
    if spaman.status_sensor is not None:
        sensors.append(
            GeckoSensor(spaman, entry, spaman.status_sensor, EntityCategory.DIAGNOSTIC)
        )
    if spaman.show_ping_sensor and spaman.ping_sensor is not None:
        sensors.append(
            GeckoSensor(spaman, entry, spaman.ping_sensor, EntityCategory.DIAGNOSTIC)
        )
    if spaman.last_data_sensor is not None:
        sensors.append(
            GeckoSensor(
                spaman, entry, spaman.last_data_sensor, EntityCategory.DIAGNOSTIC
            )
        )
    if spaman.radio_sensor is not None:
        sensors.append(
            GeckoSensor(spaman, entry, spaman.radio_sensor, EntityCategory.DIAGNOSTIC)
        )
    if spaman.channel_sensor is not None:
        sensors.append(
            GeckoSensor(spaman, entry, spaman.channel_sensor, EntityCategory.DIAGNOSTIC)
        )
    if spaman.can_use_facade and spaman.facade is not None:
        if spaman.facade.water_heater.is_available:
            sensors.append(
                GeckoCurrentTemperatureSensor(
                    spaman,
                    entry,
                    spaman.facade.water_heater.current_temperature_sensor,
                    spaman.facade.water_heater,
                )
            )
            sensors.append(
                GeckoSensor(
                    spaman, entry, spaman.facade.water_heater.target_temperature_sensor
                )
            )
            sensors.append(
                GeckoSensor(
                    spaman,
                    entry,
                    spaman.facade.water_heater.real_target_temperature_sensor,
                )
            )
        sensors.extend(
            GeckoSensor(spaman, entry, sensor) for sensor in spaman.facade.sensors
        )
        if spaman.facade.reminders_manager.is_available:
            sensors.extend(
                GeckoReminderSensor(spaman, entry, reminder.reminder_type)
                for reminder in spaman.facade.reminders_manager.reminders
            )
        sensors.append(GeckoErrorTextSensor(spaman, entry, spaman.facade.error_sensor))
        if spaman.facade.mrsteam.is_available:
            sensors.append(
                GeckoSensor(spaman, entry, spaman.facade.mrsteam.remaining_runtime)
            )
        if spaman.facade.water_care.is_available:
            sensors.append(GeckoWatercareSchedulesSensor(spaman, entry))
    async_add_entities(sensors)
    spaman.platform_loaded(SENSOR)


class GeckoSensor(GeckoEntity, SensorEntity):
    """Gecko Sensor class."""

    @property
    def native_value(self) -> Any:
        """Return the native value of the sensor."""
        return self._automation_entity.state

    @property
    def native_unit_of_measurement(self) -> str:
        """Return the unit of measurement."""
        return self._automation_entity.unit_of_measurement

    @property
    def device_class(self) -> str:
        """Return the device class of the sensor."""
        return self._automation_entity.device_class


class GeckoReminderSensor(GeckoEntityBase, SensorEntity):
    """Gecko reminder sensor class."""

    def __init__(
        self,
        spaman: GeckoSpaManager,
        config_entry: ConfigEntry,
        reminder_type: GeckoReminderType,
    ) -> None:
        """Initialize the reminder sensor."""
        super().__init__(
            spaman,
            config_entry,
            f"{spaman.unique_id}-{GeckoReminderType.to_string(reminder_type)}",
            f"{GeckoReminderSensor.type_to_name(reminder_type)} due",
            spaman.spa_name,
        )
        self._reminder_type = reminder_type
        self.spaman.facade.reminders_manager.watch(self._on_change)

    @property
    def native_value(self) -> datetime | None:
        """Get the sensor native value."""
        if self.spaman.facade is None:
            return None
        reminder = self.spaman.facade.reminders_manager.get_reminder(
            self._reminder_type
        )
        if reminder is None:
            return None
        today = datetime.now(tz=UTC).date()
        midnight = datetime(today.year, today.month, today.day, 0, 0, 0, 0, UTC)
        return midnight + timedelta(reminder.days)

    @property
    def native_unit_of_measurement(self) -> str | None:
        """Get native unit of measurement."""
        return None

    @property
    def device_class(self) -> str:
        """Get device class."""
        return "timestamp"

    @property
    def icon(self) -> str:
        """Get icon."""
        return "mdi:reminder"

    @staticmethod
    def type_to_name(thetype: GeckoReminderType) -> str:  # noqa: PLR0911
        """Convert type to name."""
        # This should go via strings.json at some point
        if thetype == GeckoReminderType.RINSE_FILTER:
            return "Rinse filter"
        if thetype == GeckoReminderType.CLEAN_FILTER:
            return "Clean filter"
        if thetype == GeckoReminderType.CHANGE_WATER:
            return "Change water"
        if thetype == GeckoReminderType.CHECK_SPA:
            return "Check Spa"
        if thetype == GeckoReminderType.CHANGE_OZONATOR:
            return "Change Ozonator"
        if thetype == GeckoReminderType.CHANGE_VISION_CARTRIDGE:
            return "Change Vision cartridge"
        return "Unknown"

    def _on_change(self, _sender: Any, _old_value: Any, _new_value: Any) -> None:
        """Notify HA of the change."""
        if self.hass is not None:
            self.async_schedule_update_ha_state(force_refresh=True)


class GeckoErrorTextSensor(GeckoEntityBase, SensorEntity):
    """Gecko text error sensor class."""

    def __init__(
        self,
        spaman: GeckoSpaManager,
        config_entry: ConfigEntry,
        error_sensor: GeckoErrorSensor,
    ) -> None:
        """Initialize the error text sensor."""
        super().__init__(
            spaman,
            config_entry,
            f"{spaman.unique_id}-ERR",
            "Error(s)",
            spaman.spa_name,
        )
        self._error_sensor = error_sensor
        self._error_sensor.watch(self._on_change)
        self._entity_category = EntityCategory.DIAGNOSTIC

    @property
    def native_value(self) -> str | None:
        """Get native value."""
        if self.spaman.facade is None:
            return None
        return self._error_sensor.state

    @property
    def native_unit_of_measurement(self) -> str | None:
        """Get unit of measurement."""
        return None

    @property
    def icon(self) -> str:
        """Get icon."""
        return "mdi:alert"

    def _on_change(self, _sender: Any, _old_value: Any, _new_value: Any) -> None:
        """Notify HA of the change."""
        if self.hass is not None:
            self.async_schedule_update_ha_state(force_refresh=True)


class GeckoWatercareSchedulesSensor(GeckoEntityBase, SensorEntity):
    """Sensor exposing the spa's currently configured watercare schedules.

    Unlike the other sensors in this module, this one has no single geckolib
    Observable to wrap and `.watch()` for push updates -- it actively fetches
    the full schedule list itself, so it polls on SCAN_INTERVAL (module level,
    above) via the standard should_poll/async_update mechanism instead. It
    additionally listens for SIGNAL_WATERCARE_SCHEDULES_UPDATED so it refreshes
    right away whenever an add/modify/delete/refresh watercare schedule service
    call completes, rather than waiting for the next scheduled poll.
    """

    _attr_icon = "mdi:calendar-clock"

    def __init__(self, spaman: GeckoSpaManager, config_entry: ConfigEntry) -> None:
        """Initialize the watercare schedules sensor."""
        super().__init__(
            spaman,
            config_entry,
            f"{spaman.unique_id}-WATERCARE-SCHEDULES",
            "Watercare schedules",
            spaman.spa_name,
        )
        self._entity_category = EntityCategory.DIAGNOSTIC
        self._state: int | None = None
        self._schedules: list[dict[str, Any]] = []
        self._last_updated: str | None = None
        self._remove_dispatcher_listener: Callable[[], None] | None = None

    @property
    def should_poll(self) -> bool:
        """Poll on SCAN_INTERVAL; there's no backing Observable to push updates."""
        return True

    @property
    def native_value(self) -> int | None:
        """Return the number of watercare schedules currently configured."""
        return self._state

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return the parsed schedule list plus when it was last fetched."""
        return {
            "schedules": self._schedules,
            "last_updated": self._last_updated,
        }

    async def async_added_to_hass(self) -> None:
        """Subscribe to the schedules-updated signal once added to hass."""
        await super().async_added_to_hass()
        self._remove_dispatcher_listener = async_dispatcher_connect(
            self.hass,
            SIGNAL_WATERCARE_SCHEDULES_UPDATED,
            self._async_handle_signal_refresh,
        )

    async def async_will_remove_from_hass(self) -> None:
        """Unsubscribe from the schedules-updated signal on removal."""
        await super().async_will_remove_from_hass()
        if self._remove_dispatcher_listener is not None:
            self._remove_dispatcher_listener()
            self._remove_dispatcher_listener = None

    async def _async_handle_signal_refresh(self) -> None:
        """Refresh immediately in response to a watercare schedule service call."""
        await self._async_refresh_schedules()
        if self.hass is not None:
            self.async_write_ha_state()

    async def async_update(self) -> None:
        """Poll the spa for the current watercare schedules."""
        await self._async_refresh_schedules()

    async def _async_refresh_schedules(self) -> None:
        """Fetch and parse the watercare schedules from the spa, defensively.

        Everything that can fail -- the spa being unreachable, or the fetch
        succeeding but returning something the parsing below can't handle
        (None, an unexpected shape, a schedule missing an expected attribute)
        -- is caught here, in the same try block, so a bad poll leaves this
        entity merely unavailable (with a warning logged) rather than raising
        out of async_update() and disrupting the poll loop.
        """
        if not self.spaman.can_use_facade or self.spaman.facade is None:
            self._attr_available = False
            return
        try:
            schedules = await self.spaman.facade.water_care.async_get_schedules()
            parsed = [
                {
                    "schedule_number": schedule.schedule_number,
                    "water_care_mode": _WATER_CARE_ID_TO_NAME.get(
                        schedule.water_care_id, str(schedule.water_care_id)
                    ),
                    "schedule_type": _SCHEDULE_TYPE_ID_TO_NAME.get(
                        schedule.schedule_type, str(schedule.schedule_type)
                    ),
                    "start_day": schedule.start_day,
                    "stop_day": schedule.stop_day,
                    "start_time": f"{schedule.start_hour:02d}:{schedule.start_minute:02d}",
                    "stop_time": f"{schedule.stop_hour:02d}:{schedule.stop_minute:02d}",
                }
                for schedule in schedules
            ]
            self._schedules = parsed
            self._state = len(parsed)
            self._last_updated = datetime.now(tz=UTC).isoformat()
            self._attr_available = True
        except Exception:  # noqa: BLE001 - defensive: never let a bad poll crash the loop
            _LOGGER.warning(
                "Failed to refresh watercare schedules for %s",
                self.spaman.spa_name,
                exc_info=True,
            )
            self._attr_available = False


class GeckoCurrentTemperatureSensor(GeckoSensor):
    """Current temperature sensor."""

    def __init__(
        self,
        spaman: GeckoSpaManager,
        config_entry: ConfigEntry,
        automation_entity: GeckoAutomationBase,
        valid_entity: GeckoAutomationBase,
        entity_category: EntityCategory | None = None,
    ) -> None:
        """Initialize the current temp sensor."""
        super().__init__(spaman, config_entry, automation_entity, entity_category)
        self.valid_entity = valid_entity
        self.valid_entity.watch(self._on_change)

    def _on_change(self, _sender: Any, _old_value: Any, _new_value: Any) -> None:
        self._attr_available = self.valid_entity.is_available
        return super()._on_change(_sender, _old_value, _new_value)
