"""Gateway fast-path handler for /light Home Assistant controls.

This module intentionally avoids the LLM agent loop. Slash command text goes
straight to Home Assistant via its REST API and returns a compact
WhatsApp-friendly confirmation.

Supported forms:
- /light                  -> toggle all configured lights
- /light on               -> turn all configured lights on
- /light off              -> turn all configured lights off
- /light kitchen          -> toggle kitchen lights
- /light kitchen on       -> turn kitchen lights on
- /light kitchen off      -> turn kitchen lights off
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any


_STATE_ALIASES = {
    "on": "on",
    "off": "off",
    "toggle": "toggle",
    "tog": "toggle",
    "1": "on",
    "0": "off",
    "true": "on",
    "false": "off",
    "yes": "on",
    "no": "off",
}


@dataclass(frozen=True)
class LightTarget:
    key: str
    label: str
    control_entity: str
    verify_entities: tuple[str, ...]
    aliases: tuple[str, ...]


# These are the currently verified light-like entities in Aryeh's HA instance.
# They are still checked live before every action; failed/missing states produce
# an error instead of silently assuming stale inventory.
_TARGETS: tuple[LightTarget, ...] = (
    LightTarget(
        key="all",
        label="All lights",
        control_entity="switch.all_lights",
        verify_entities=(
            "switch.shellyplus2pm_a0dd6c4ea244_output_0",
            "switch.shellyplus2pm_a0dd6c4ea244_output_1",
            "switch.ac_lounge_panel_light",
        ),
        aliases=("all", "everything", "everywhere", "house", "home", "flat", "apartment"),
    ),
    LightTarget(
        key="kitchen",
        label="Kitchen lights",
        control_entity="switch.kitchen_lights",
        verify_entities=(
            "switch.shellyplus2pm_a0dd6c4ea244_output_0",
            "switch.shellyplus2pm_a0dd6c4ea244_output_1",
        ),
        aliases=("kitchen", "kitchen lights", "kitchen light"),
    ),
    LightTarget(
        key="lounge",
        label="Lounge panel light",
        control_entity="switch.ac_lounge_panel_light",
        verify_entities=("switch.ac_lounge_panel_light",),
        aliases=("lounge", "living", "living room", "salon", "ac", "panel", "panel light"),
    ),
)


_DOPPLER_CACHE: tuple[str, str] | None = None


def _normalize(text: str) -> str:
    return " ".join((text or "").strip().lower().replace("_", " ").replace("-", " ").split())


def _get_ha_config() -> tuple[str, str]:
    global _DOPPLER_CACHE
    base = (
        os.getenv("HOMEASSISTANT_URL")
        or os.getenv("HASS_URL")
        or os.getenv("HA_URL")
        or ""
    ).rstrip("/")
    token = os.getenv("HOMEASSISTANT_TOKEN") or os.getenv("HASS_TOKEN") or os.getenv("HA_TOKEN") or ""
    if base and token:
        return base, token
    if _DOPPLER_CACHE is not None:
        return _DOPPLER_CACHE

    # The gateway systemd unit does not necessarily expose HA secrets directly.
    # Aryeh's Hermes production secrets are in Doppler; retrieve only the needed
    # values in-process and never print/log them.
    try:
        proc = subprocess.run(
            [
                "doppler",
                "run",
                "--project",
                "hermes",
                "--config",
                "prd",
                "--",
                "python",
                "-c",
                (
                    "import os,json; "
                    "print(json.dumps({'base': (os.getenv('HOMEASSISTANT_URL') or os.getenv('HASS_URL') or os.getenv('HA_URL') or ''), "
                    "'token': (os.getenv('HOMEASSISTANT_TOKEN') or os.getenv('HASS_TOKEN') or os.getenv('HA_TOKEN') or '')}))"
                ),
            ],
            check=False,
            capture_output=True,
            text=True,
            timeout=10,
        )
        if proc.returncode == 0:
            payload = json.loads(proc.stdout or "{}")
            doppler_base = str(payload.get("base") or "").rstrip("/")
            doppler_token = str(payload.get("token") or "")
            if doppler_base and doppler_token:
                _DOPPLER_CACHE = (doppler_base, doppler_token)
                return _DOPPLER_CACHE
    except Exception:
        pass
    return base, token


def _ha_request(path: str, data: dict[str, Any] | None = None) -> Any:
    base, token = _get_ha_config()
    if not base or not token:
        raise RuntimeError("Home Assistant is not configured for /light (HASS_URL/HASS_TOKEN or HOMEASSISTANT_URL/HOMEASSISTANT_TOKEN required).")
    body = None if data is None else json.dumps(data).encode("utf-8")
    req = urllib.request.Request(
        base + path,
        data=body,
        headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"},
        method="GET" if data is None else "POST",
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        text = resp.read().decode("utf-8")
        return json.loads(text) if text else None


def _state(entity_id: str) -> str | None:
    try:
        payload = _ha_request("/api/states/" + entity_id)
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return None
        raise
    if isinstance(payload, dict):
        state = payload.get("state")
        return str(state) if state is not None else None
    return None


def _states(entity_ids: tuple[str, ...] | list[str]) -> dict[str, str | None]:
    return {entity_id: _state(entity_id) for entity_id in entity_ids}


def _call_turn_service(entity_id: str, desired_state: str) -> None:
    domain = entity_id.split(".", 1)[0]
    if domain in {"switch", "light", "input_boolean"}:
        service_domain = domain
    else:
        service_domain = "homeassistant"
    service = "turn_on" if desired_state == "on" else "turn_off"
    _ha_request(f"/api/services/{service_domain}/{service}", {"entity_id": entity_id})


def _target_by_key(key: str) -> LightTarget | None:
    normalized = _normalize(key)
    for target in _TARGETS:
        if normalized == target.key or normalized in target.aliases:
            return target
    return None


def _parse_light_args(raw_args: str) -> tuple[LightTarget | None, str | None, str | None]:
    """Return (target, desired_state, error). desired_state None means toggle."""
    args = _normalize(raw_args)
    if not args:
        return _target_by_key("all"), None, None

    tokens = args.split()
    if len(tokens) == 1 and tokens[0] in _STATE_ALIASES:
        return _target_by_key("all"), _STATE_ALIASES[tokens[0]], None

    last = tokens[-1]
    desired = None
    room = args
    if last in _STATE_ALIASES:
        desired = _STATE_ALIASES[last]
        room = " ".join(tokens[:-1])

    if not room:
        return _target_by_key("all"), desired, None

    target = _target_by_key(room)
    if target is None:
        supported = ", ".join(t.key for t in _TARGETS)
        return None, None, f"Unknown light target: {room}. Supported: {supported}. Usage: /light [room] [on|off]"
    return target, desired, None


def _desired_from_current(member_states: dict[str, str | None]) -> str:
    loaded_states = [state for state in member_states.values() if state is not None]
    if not loaded_states:
        return "on"
    # Toggle group semantics: if any member is off/unavailable-ish, turn the set on;
    # only turn off when every checked member is already on.
    return "off" if loaded_states and all(state == "on" for state in loaded_states) else "on"


def _format_state_list(states: dict[str, str | None]) -> str:
    short = []
    for entity_id, state in states.items():
        name = entity_id.split(".", 1)[-1]
        short.append(f"{name}: {state or 'missing'}")
    return "; ".join(short)


def _usage() -> str:
    return "Usage: /light [room] [on|off]\nExamples: /light, /light on, /light kitchen, /light kitchen on"


async def handle_light_command(event: Any) -> str:
    """Handle /light without entering the agent loop."""
    raw_args = (event.get_command_args() or "").strip()
    if raw_args in {"help", "-h", "--help", "?"}:
        return _usage()

    target, desired, error = _parse_light_args(raw_args)
    if error:
        return error
    if target is None:
        return _usage()

    entities_to_check = (target.control_entity,) + tuple(
        eid for eid in target.verify_entities if eid != target.control_entity
    )

    try:
        before = _states(entities_to_check)
        missing = [entity_id for entity_id, state in before.items() if state is None]
        if missing:
            return "I couldn't control that because these HA entities are missing: " + ", ".join(missing)

        member_before = {entity_id: before[entity_id] for entity_id in target.verify_entities if entity_id in before}
        if desired in {None, "toggle"}:
            desired = _desired_from_current(member_before or before)
        assert desired in {"on", "off"}

        _call_turn_service(target.control_entity, desired)
        time.sleep(1.0)
        after = _states(entities_to_check)

        # Group/helper state can be misleading, so if verified members did not all
        # reach the desired state, directly control the member entities and re-check.
        member_after = {entity_id: after.get(entity_id) for entity_id in target.verify_entities}
        if any(state != desired for state in member_after.values()):
            for entity_id in target.verify_entities:
                _call_turn_service(entity_id, desired)
            time.sleep(1.0)
            after = _states(entities_to_check)
            member_after = {entity_id: after.get(entity_id) for entity_id in target.verify_entities}

        ok = all(state == desired for state in member_after.values())
        if ok:
            return f"Done — {target.label} are {desired}."
        return (
            f"I sent {target.label} {desired}, but verification is mixed: "
            + _format_state_list(member_after)
        )
    except Exception as exc:
        return f"/light failed: {exc}"
