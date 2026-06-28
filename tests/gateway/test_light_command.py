from __future__ import annotations

import pytest

from gateway.light_command import handle_light_command
from hermes_cli.commands import resolve_command


class DummyEvent:
    def __init__(self, text: str):
        self.text = text

    def get_command_args(self) -> str:
        return self.text.split(" ", 1)[1] if " " in self.text else ""


def test_light_command_is_registered_for_gateway():
    cmd = resolve_command("light")

    assert cmd is not None
    assert cmd.name == "light"
    assert cmd.gateway_only is True


@pytest.mark.asyncio
async def test_light_defaults_to_all_and_toggles_on_when_any_member_is_off(monkeypatch):
    states = {
        "switch.all_lights": "on",
        "switch.shellyplus2pm_a0dd6c4ea244_output_0": "on",
        "switch.shellyplus2pm_a0dd6c4ea244_output_1": "off",
        "switch.ac_lounge_panel_light": "off",
    }
    calls = []

    def fake_ha_request(path, data=None):
        if path.startswith("/api/states/"):
            entity_id = path.rsplit("/", 1)[-1]
            return {"entity_id": entity_id, "state": states.get(entity_id)}
        calls.append((path, data))
        desired = "on" if path.endswith("/turn_on") else "off"
        entity = data["entity_id"]
        if isinstance(entity, list):
            for eid in entity:
                states[eid] = desired
        else:
            states[entity] = desired
            if entity == "switch.all_lights":
                for eid in (
                    "switch.shellyplus2pm_a0dd6c4ea244_output_0",
                    "switch.shellyplus2pm_a0dd6c4ea244_output_1",
                    "switch.ac_lounge_panel_light",
                ):
                    states[eid] = desired
        return []

    monkeypatch.setattr("gateway.light_command._ha_request", fake_ha_request)
    monkeypatch.setattr("gateway.light_command.time.sleep", lambda _seconds: None)

    response = await handle_light_command(DummyEvent("/light"))

    assert response == "Done — All lights are on."
    assert calls == [("/api/services/switch/turn_on", {"entity_id": "switch.all_lights"})]


@pytest.mark.asyncio
async def test_light_kitchen_on_uses_kitchen_helper_and_verifies_members(monkeypatch):
    states = {
        "switch.kitchen_lights": "off",
        "switch.shellyplus2pm_a0dd6c4ea244_output_0": "off",
        "switch.shellyplus2pm_a0dd6c4ea244_output_1": "off",
    }
    calls = []

    def fake_ha_request(path, data=None):
        if path.startswith("/api/states/"):
            entity_id = path.rsplit("/", 1)[-1]
            return {"entity_id": entity_id, "state": states.get(entity_id)}
        calls.append((path, data))
        desired = "on" if path.endswith("/turn_on") else "off"
        entity = data["entity_id"]
        states[entity] = desired
        if entity == "switch.kitchen_lights":
            states["switch.shellyplus2pm_a0dd6c4ea244_output_0"] = desired
            states["switch.shellyplus2pm_a0dd6c4ea244_output_1"] = desired
        return []

    monkeypatch.setattr("gateway.light_command._ha_request", fake_ha_request)
    monkeypatch.setattr("gateway.light_command.time.sleep", lambda _seconds: None)

    response = await handle_light_command(DummyEvent("/light kitchen on"))

    assert response == "Done — Kitchen lights are on."
    assert calls == [("/api/services/switch/turn_on", {"entity_id": "switch.kitchen_lights"})]


@pytest.mark.asyncio
async def test_light_kitchen_toggle_off_when_both_members_are_on(monkeypatch):
    states = {
        "switch.kitchen_lights": "on",
        "switch.shellyplus2pm_a0dd6c4ea244_output_0": "on",
        "switch.shellyplus2pm_a0dd6c4ea244_output_1": "on",
    }
    calls = []

    def fake_ha_request(path, data=None):
        if path.startswith("/api/states/"):
            entity_id = path.rsplit("/", 1)[-1]
            return {"entity_id": entity_id, "state": states.get(entity_id)}
        calls.append((path, data))
        desired = "on" if path.endswith("/turn_on") else "off"
        entity = data["entity_id"]
        states[entity] = desired
        if entity == "switch.kitchen_lights":
            states["switch.shellyplus2pm_a0dd6c4ea244_output_0"] = desired
            states["switch.shellyplus2pm_a0dd6c4ea244_output_1"] = desired
        return []

    monkeypatch.setattr("gateway.light_command._ha_request", fake_ha_request)
    monkeypatch.setattr("gateway.light_command.time.sleep", lambda _seconds: None)

    response = await handle_light_command(DummyEvent("/light kitchen"))

    assert response == "Done — Kitchen lights are off."
    assert calls == [("/api/services/switch/turn_off", {"entity_id": "switch.kitchen_lights"})]


@pytest.mark.asyncio
async def test_light_unknown_room_reports_supported_targets():
    response = await handle_light_command(DummyEvent("/light bedroom on"))

    assert "Unknown light target: bedroom" in response
    assert "Supported: all, kitchen, lounge" in response
