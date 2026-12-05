"""Regression coverage for panel diagnostics and entity history."""
from __future__ import annotations

import asyncio
import importlib.util
import sys
from types import SimpleNamespace

import pytest

from conftest import INTEGRATION_DIR
from tecom_cp import ctplus_crypto as crypto, ctplus_protocol as proto
from test_encrypted_transport import Sends, make_hub


@pytest.fixture
def platforms(make_hub, monkeypatch):
    class Entity:
        pass

    class RestoreEntity:
        pass

    class SensorEntity(Entity):
        pass

    modules = {
        "homeassistant.components.binary_sensor": SimpleNamespace(
            BinarySensorEntity=Entity,
            BinarySensorDeviceClass=SimpleNamespace(OPENING="opening"),
        ),
        "homeassistant.components.lock": SimpleNamespace(
            LockEntity=Entity, LockEntityFeature=SimpleNamespace(OPEN=1),
        ),
        "homeassistant.components.sensor": SimpleNamespace(SensorEntity=SensorEntity),
        "homeassistant.components.switch": SimpleNamespace(SwitchEntity=Entity),
        "homeassistant.const": SimpleNamespace(MAX_LENGTH_STATE_STATE=255),
        "homeassistant.helpers.entity": SimpleNamespace(DeviceInfo=dict, Entity=Entity),
        "homeassistant.helpers.entity_platform": SimpleNamespace(AddEntitiesCallback=object),
        "homeassistant.helpers.restore_state": SimpleNamespace(RestoreEntity=RestoreEntity),
    }
    for name, module in modules.items():
        monkeypatch.setitem(sys.modules, name, module)

    result = {}
    for name in ("binary_sensor", "lock", "sensor", "switch"):
        spec = importlib.util.spec_from_file_location(
            f"tecom_cp.{name}", INTEGRATION_DIR / f"{name}.py"
        )
        module = importlib.util.module_from_spec(spec)
        monkeypatch.setitem(sys.modules, spec.name, module)
        spec.loader.exec_module(module)
        result[name] = module
    return SimpleNamespace(**result, sensor_base=SensorEntity)


def test_panel_poll_updates_only_relevant_entities(make_hub, platforms):
    async def run():
        hub = make_hub(crypto.ENC_NONE)
        hub._transport_obj = Sends()
        hub._panel_ack_delay_seconds = 0
        hub.state.door_lock[17] = "locked"
        hub.state.ras_status[3] = 0x11
        hub.state.relays[1] = False

        def poll_input(number, status, seq):
            body = bytes([0x0A, 3]) + number.to_bytes(2, "little") + bytes([status])
            frame = proto.Frame(proto.TYPE_EVENT_OR_DATA, seq, body=body)
            hub._on_ctplus_datagram(frame.to_bytes(), hub._udp_last_peer)

        poll_input(1, 0x60, 1)
        poll_input(2, 0x60, 2)
        input_entity = platforms.binary_sensor.TecomInputBinarySensor(hub, 1)
        idle_entities = (
            platforms.lock.TecomDoorLock(hub, 17),
            platforms.lock.TecomRasDoorLock(hub, 3),
            platforms.binary_sensor.TecomDoorContactBinarySensor(hub, 17),
            platforms.switch.TecomRelaySwitch(hub, 1),
        )
        input_attrs = input_entity.extra_state_attributes
        idle_attrs = [entity.extra_state_attributes for entity in idle_entities]
        diagnostics = platforms.sensor.TecomLastEventSensor(hub)

        # An unrelated event can advance the shared code and object before the next poll.
        hub.state.last_event_code = 0x96
        hub.state.last_event_object = 2
        poll_input(1, 0x60, 3)
        assert input_entity.extra_state_attributes == input_attrs
        assert [entity.extra_state_attributes for entity in idle_entities] == idle_attrs
        assert diagnostics.native_value == "Inputs 1-1"
        assert diagnostics.extra_state_attributes["last_event"] == "Inputs 1-1"
        assert diagnostics.extra_state_attributes["last_event_code"] == 0x96
        assert diagnostics.extra_state_attributes["last_event_object"] == 2

        poll_input(1, 0x20, 4)
        assert input_entity.is_on is True
        assert input_entity.extra_state_attributes["raw_status"] == 0x20
        assert [entity.extra_state_attributes for entity in idle_entities] == idle_attrs

    asyncio.run(run())


def test_diagnostic_sensor_keeps_full_message(make_hub, platforms):
    hub = make_hub(crypto.ENC_NONE)
    diagnostics = platforms.sensor.TecomLastEventSensor(hub)
    assert isinstance(diagnostics, platforms.sensor_base)
    assert diagnostics.native_value is None
    message = "Diagnostic message " * 20
    hub.state.last_event = message
    assert diagnostics.native_value == message[:255]
    assert diagnostics.extra_state_attributes["last_event"] == message
