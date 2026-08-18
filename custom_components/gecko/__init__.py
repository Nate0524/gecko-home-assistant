"""
Custom integration to integrate Gecko Alliance spa with Home Assistant.

For more details about this integration, please refer to
https://github.com/gazoodle/gecko-home-assistant
"""

import logging
import uuid

from geckolib.driver.protocol.watercare import (
    GeckoScheduleType,
    GeckoWaterCareId,
    GeckoWatercareSchedule,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, ServiceCall

from .const import (
    CONF_CLIENT_ID,
    CONF_SPA_ADDRESS,
    CONF_SPA_IDENTIFIER,
    CONF_SPA_NAME,
    DOMAIN,
    STARTUP_MESSAGE,
)
from .spa_manager import GeckoSpaManager

_LOGGER = logging.getLogger(__name__)



MODE_NAME_TO_ID = {
    "away_from_home": GeckoWaterCareId.AWAY_FROM_HOME,
    "standard": GeckoWaterCareId.STANDARD,
    "energy_saving": GeckoWaterCareId.ENERGY_SAVING,
    "super_energy_saving": GeckoWaterCareId.SUPER_ENERGY_SAVING,
    "weekender": GeckoWaterCareId.WEEKENDER,
}
SCHEDULE_TYPE_NAME_TO_ID = {
    "economy": GeckoScheduleType.ECONOMY,
    "filtration": GeckoScheduleType.FILTRATION,
}


def _get_spaman(hass: HomeAssistant) -> GeckoSpaManager | None:
    """Grab the (only) loaded spa manager. Assumes a single-spa setup."""
    entries = hass.data.get(DOMAIN, {})
    return next(iter(entries.values()), None)


async def _notify(hass: HomeAssistant, title: str, message: str) -> None:
    await hass.services.async_call(
        "persistent_notification",
        "create",
        {"title": title, "message": message},
        blocking=False,
    )


async def _async_handle_add_schedule(hass: HomeAssistant, call: ServiceCall) -> None:
    spaman = _get_spaman(hass)
    if spaman is None or not spaman.can_use_facade or spaman.facade is None:
        await _notify(hass, "Gecko Watercare", "Spa not connected, cannot add schedule.")
        return
    schedule = GeckoWatercareSchedule(
        water_care_id=MODE_NAME_TO_ID[call.data["mode"]],
        schedule_type=SCHEDULE_TYPE_NAME_TO_ID[call.data["schedule_type"]],
        schedule_number=0,  # spa assigns the real slot on add; harmless placeholder
        start_day=int(call.data["start_day"]),
        stop_day=int(call.data["stop_day"]),
        start_hour=int(call.data["start_time"].split(":")[0]),
        start_minute=int(call.data["start_time"].split(":")[1]),
        stop_hour=int(call.data["stop_time"].split(":")[0]),
        stop_minute=int(call.data["stop_time"].split(":")[1]),
    )
    ok = await spaman.facade.water_care.async_add_schedule(schedule)
    await _notify(
        hass,
        "Gecko Watercare",
        f"Add schedule {'succeeded' if ok else 'FAILED (spa did not acknowledge)'}: {schedule}",
    )


async def _async_handle_modify_schedule(hass: HomeAssistant, call: ServiceCall) -> None:
    spaman = _get_spaman(hass)
    if spaman is None or not spaman.can_use_facade or spaman.facade is None:
        await _notify(hass, "Gecko Watercare", "Spa not connected, cannot modify schedule.")
        return
    schedule = GeckoWatercareSchedule(
        water_care_id=MODE_NAME_TO_ID[call.data["mode"]],
        schedule_type=SCHEDULE_TYPE_NAME_TO_ID[call.data["schedule_type"]],
        schedule_number=int(call.data["schedule_number"]),
        start_day=int(call.data["start_day"]),
        stop_day=int(call.data["stop_day"]),
        start_hour=int(call.data["start_time"].split(":")[0]),
        start_minute=int(call.data["start_time"].split(":")[1]),
        stop_hour=int(call.data["stop_time"].split(":")[0]),
        stop_minute=int(call.data["stop_time"].split(":")[1]),
    )
    ok = await spaman.facade.water_care.async_modify_schedule(schedule)
    await _notify(
        hass,
        "Gecko Watercare",
        f"Modify schedule {'succeeded' if ok else 'FAILED (spa did not acknowledge)'}: {schedule}",
    )


async def _async_handle_delete_schedule(hass: HomeAssistant, call: ServiceCall) -> None:
    spaman = _get_spaman(hass)
    if spaman is None or not spaman.can_use_facade or spaman.facade is None:
        await _notify(hass, "Gecko Watercare", "Spa not connected, cannot delete schedule.")
        return
    schedule = GeckoWatercareSchedule(
        water_care_id=MODE_NAME_TO_ID[call.data["mode"]],
        schedule_type=SCHEDULE_TYPE_NAME_TO_ID[call.data["schedule_type"]],
        schedule_number=int(call.data["schedule_number"]),
        start_day=0,
        stop_day=0,
        start_hour=0,
        start_minute=0,
        stop_hour=0,
        stop_minute=0,
    )
    ok = await spaman.facade.water_care.async_delete_schedule(schedule)
    await _notify(
        hass,
        "Gecko Watercare",
        f"Delete schedule {'succeeded' if ok else 'FAILED (spa did not acknowledge)'}: "
        f"mode={call.data['mode']} type={call.data['schedule_type']} "
        f"number={call.data['schedule_number']}",
    )


async def _async_handle_refresh_schedules(hass: HomeAssistant, _call: ServiceCall) -> None:
    spaman = _get_spaman(hass)
    if spaman is None or not spaman.can_use_facade or spaman.facade is None:
        await _notify(hass, "Gecko Watercare", "Spa not connected, cannot read schedules.")
        return
    schedules = await spaman.facade.water_care.async_get_schedules()
    if not schedules:
        await _notify(hass, "Gecko Watercare Schedules", "No schedules found on the spa.")
        return
    mode_names = {v: k for k, v in MODE_NAME_TO_ID.items()}
    lines = []
    for s in sorted(schedules, key=lambda x: (x.water_care_id, x.schedule_number)):
        mode_name = mode_names.get(s.water_care_id, str(s.water_care_id))
        day_names = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"]
        day_str = (
            day_names[s.start_day]
            if s.start_day == s.stop_day
            else f"{day_names[s.start_day]}-{day_names[s.stop_day]}"
        )
        lines.append(
            f"**{mode_name}** #{s.schedule_number} ({s.schedule_type.name.title()}): "
            f"{day_str} {s.start_hour:02d}:{s.start_minute:02d}-"
            f"{s.stop_hour:02d}:{s.stop_minute:02d}"
        )
    await _notify(hass, "Gecko Watercare Schedules", "\n\n".join(lines))


async def _async_handle_set_channel(hass: HomeAssistant, call: ServiceCall) -> None:
    spaman = _get_spaman(hass)
    if spaman is None or not spaman.can_use_facade or spaman.facade is None:
        await _notify(hass, "Gecko", "Spa not connected, cannot set channel.")
        return
    ok = await spaman.async_set_channel(int(call.data["channel"]))
    await _notify(
        hass,
        "Gecko RF Channel",
        f"Channel change {'succeeded' if ok else 'FAILED (spa did not acknowledge)'}.",
    )


async def _async_handle_rename(hass: HomeAssistant, call: ServiceCall) -> None:
    spaman = _get_spaman(hass)
    if spaman is None or not spaman.can_use_facade or spaman.facade is None:
        await _notify(hass, "Gecko", "Spa not connected, cannot rename module.")
        return
    ok = await spaman.async_set_intouch_name(call.data["name"])
    await _notify(
        hass,
        "Gecko Rename",
        f"Rename {'succeeded' if ok else 'FAILED (spa did not acknowledge)'}.",
    )


def async_register_gecko_services(hass: HomeAssistant) -> None:
    """Register the watercare/channel/rename services once.

    NOTE: each handler MUST be a real `async def` function passed directly to
    async_register -- wrapping an async call in a plain `lambda` (`lambda call:
    some_async_fn(call)`) is a classic bug: the lambda is a *sync* callable that
    returns a coroutine object, which Home Assistant's service dispatcher never
    awaits (it only awaits handlers it detects as coroutine functions via
    asyncio.iscoroutinefunction). The service call still reports success, but the
    handler body silently never runs -- confirmed via
    "RuntimeWarning: coroutine '...' was never awaited" in the logs.
    """
    if hass.services.has_service(DOMAIN, "add_watercare_schedule"):
        return  # already registered by an earlier config entry load

    async def _add_schedule_handler(call: ServiceCall) -> None:
        await _async_handle_add_schedule(hass, call)

    async def _modify_schedule_handler(call: ServiceCall) -> None:
        await _async_handle_modify_schedule(hass, call)

    async def _delete_schedule_handler(call: ServiceCall) -> None:
        await _async_handle_delete_schedule(hass, call)

    async def _refresh_schedules_handler(call: ServiceCall) -> None:
        await _async_handle_refresh_schedules(hass, call)

    async def _set_channel_handler(call: ServiceCall) -> None:
        await _async_handle_set_channel(hass, call)

    async def _rename_handler(call: ServiceCall) -> None:
        await _async_handle_rename(hass, call)

    hass.services.async_register(DOMAIN, "add_watercare_schedule", _add_schedule_handler)
    hass.services.async_register(DOMAIN, "modify_watercare_schedule", _modify_schedule_handler)
    hass.services.async_register(DOMAIN, "delete_watercare_schedule", _delete_schedule_handler)
    hass.services.async_register(DOMAIN, "refresh_watercare_schedules", _refresh_schedules_handler)
    hass.services.async_register(DOMAIN, "set_rf_channel", _set_channel_handler)
    hass.services.async_register(DOMAIN, "rename_intouch", _rename_handler)

async def async_migrate_entry(hass: HomeAssistant, config_entry: ConfigEntry) -> bool:
    """Migrate old entry."""
    _LOGGER.debug("Migrating from version %s", config_entry.version)

    if config_entry.version == 1:
        new = {**config_entry.data}
        new[CONF_CLIENT_ID] = f"{uuid.uuid4()}"

        config_entry.version = 2
        hass.config_entries.async_update_entry(config_entry, data=new)

    _LOGGER.debug("Migration to version %s successful", config_entry.version)

    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up this integration using UI."""
    if hass.data.get(DOMAIN) is None:
        hass.data.setdefault(DOMAIN, {})
        _LOGGER.info(STARTUP_MESSAGE)

    spa_identifier = None
    spa_address = None
    spa_name = None

    if CONF_SPA_ADDRESS in entry.data:
        spa_address = entry.data.get(CONF_SPA_ADDRESS)
    if CONF_SPA_NAME in entry.data:
        spa_name = entry.data.get(CONF_SPA_NAME)
    spa_identifier = entry.data.get(CONF_SPA_IDENTIFIER)
    client_id = entry.data.get(CONF_CLIENT_ID)

    _LOGGER.debug(
        "Setup entry for UUID %s, ID %s, address %s (%s)",
        client_id,
        spa_identifier,
        spa_address,
        spa_name,
    )

    spaman = GeckoSpaManager(
        client_id,
        hass,
        entry,
        spa_identifier=spa_identifier,
        spa_address=spa_address,
        spa_name=spa_name,
    )
    await spaman.__aenter__()

    hass.data[DOMAIN][entry.entry_id] = spaman

    async_register_gecko_services(hass)

    entry.async_on_unload(entry.add_update_listener(async_reload_entry))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Handle removal of an entry."""
    spaman: GeckoSpaManager = hass.data[DOMAIN][entry.entry_id]
    unloaded = await spaman.unload_platforms()
    if unloaded:
        _LOGGER.debug("Close SpaMan")
        await spaman.async_reset()
        await spaman.__aexit__()
        hass.data[DOMAIN].pop(entry.entry_id)
    return unloaded


async def async_reload_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Reload config entry."""
    await async_unload_entry(hass, entry)
    await async_setup_entry(hass, entry)
