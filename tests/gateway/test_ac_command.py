from __future__ import annotations

import pytest

from gateway.ac_command import handle_ac_command, parse_ac_natural_language
from hermes_cli.commands import resolve_command


class DummyEvent:
    def __init__(self, text: str):
        self.text = text

    def get_command_args(self) -> str:
        return self.text.split(" ", 1)[1] if " " in self.text else ""


def test_ac_command_is_registered_for_gateway():
    cmd = resolve_command("ac")

    assert cmd is not None
    assert cmd.name == "ac"
    assert cmd.gateway_only is True


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("turn on AC", "on"),
        ("Turn on the AC", "on"),
        ("please turn the air conditioner on", "on"),
        ("AC on", "on"),
        ("turn off AC", "off"),
        ("Turn the A/C off", "off"),
        ("please turn off air conditioning", "off"),
        ("AC off", "off"),
        ("turn on the lights", None),
        ("make it colder", None),
        ("/ac on", None),
    ],
)
def test_parse_ac_natural_language_is_strict(text, expected):
    assert parse_ac_natural_language(text) == expected


@pytest.mark.asyncio
async def test_ac_on_uses_climate_turn_on_and_verifies_non_off_state(monkeypatch):
    states = {"climate.ac_lounge": "off"}
    calls = []

    def fake_ha_request(path, data=None):
        if path.startswith("/api/states/"):
            entity_id = path.rsplit("/", 1)[-1]
            return {"entity_id": entity_id, "state": states.get(entity_id)}
        calls.append((path, data))
        states[data["entity_id"]] = "cool" if path.endswith("/turn_on") else "off"
        return []

    monkeypatch.setattr("gateway.light_command._ha_request", fake_ha_request)
    monkeypatch.setattr("gateway.ac_command._ha_request", fake_ha_request)
    monkeypatch.setattr("gateway.ac_command.time.sleep", lambda _seconds: None)

    response = await handle_ac_command(DummyEvent("/ac on"))

    assert response == "Done — AC is on."
    assert calls == [("/api/services/climate/turn_on", {"entity_id": "climate.ac_lounge"})]


@pytest.mark.asyncio
async def test_ac_off_uses_climate_turn_off_and_verifies_off(monkeypatch):
    states = {"climate.ac_lounge": "cool"}
    calls = []

    def fake_ha_request(path, data=None):
        if path.startswith("/api/states/"):
            entity_id = path.rsplit("/", 1)[-1]
            return {"entity_id": entity_id, "state": states.get(entity_id)}
        calls.append((path, data))
        states[data["entity_id"]] = "off"
        return []

    monkeypatch.setattr("gateway.light_command._ha_request", fake_ha_request)
    monkeypatch.setattr("gateway.ac_command._ha_request", fake_ha_request)
    monkeypatch.setattr("gateway.ac_command.time.sleep", lambda _seconds: None)

    response = await handle_ac_command(DummyEvent("/ac off"))

    assert response == "Done — AC is off."
    assert calls == [("/api/services/climate/turn_off", {"entity_id": "climate.ac_lounge"})]


@pytest.mark.asyncio
async def test_ac_plain_language_can_pass_desired_state_directly(monkeypatch):
    states = {"climate.ac_lounge": "off"}
    calls = []

    def fake_ha_request(path, data=None):
        if path.startswith("/api/states/"):
            return {"entity_id": "climate.ac_lounge", "state": states["climate.ac_lounge"]}
        calls.append((path, data))
        states[data["entity_id"]] = "heat"
        return []

    monkeypatch.setattr("gateway.ac_command._ha_request", fake_ha_request)
    monkeypatch.setattr("gateway.ac_command.time.sleep", lambda _seconds: None)

    response = await handle_ac_command(DummyEvent("turn on AC"), desired_state="on")

    assert response == "Done — AC is on."
    assert calls == [("/api/services/climate/turn_on", {"entity_id": "climate.ac_lounge"})]


@pytest.mark.asyncio
async def test_ac_unknown_args_show_usage():
    response = await handle_ac_command(DummyEvent("/ac toggle"))

    assert response == "Usage: /ac on or /ac off"
