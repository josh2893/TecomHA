"""Sensors for Tecom ChallengerPlus."""

from __future__ import annotations

from homeassistant.components.sensor import SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import MAX_LENGTH_STATE_STATE
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN

async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    hub = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([TecomLastEventSensor(hub)], True)

class TecomLastEventSensor(SensorEntity):
    _attr_has_entity_name = True
    _attr_name = "Last event"
    _attr_icon = "mdi:message-text"

    def __init__(self, hub) -> None:
        self._hub = hub
        self._attr_unique_id = f"{hub.entry.entry_id}_last_event"
        self._unsub = None

    async def async_added_to_hass(self) -> None:
        self._unsub = self._hub.add_listener(self.async_write_ha_state)

    async def async_will_remove_from_hass(self) -> None:
        if self._unsub:
            self._unsub()
            self._unsub = None

    @property
    def native_value(self) -> str | None:
        last_event = self._hub.state.last_event
        if last_event is None:
            return None
        return last_event[:MAX_LENGTH_STATE_STATE]

    @property
    def extra_state_attributes(self):
        return {
            "last_event": self._hub.state.last_event,
            "last_event_code": getattr(self._hub.state, "last_event_code", None),
            "last_event_object": getattr(self._hub.state, "last_event_object", None),
            "last_event_raw": getattr(self._hub.state, "last_event_raw", None),
            "input_mapping_mode": getattr(self._hub, "input_mapping_mode", None),
            "type_offset": getattr(self._hub, "_type_offset", None),
            "type_offset_known": getattr(self._hub, "_type_offset_known", False),
            "door_status_inited": getattr(self._hub, "_door_status_inited", False),
        }
