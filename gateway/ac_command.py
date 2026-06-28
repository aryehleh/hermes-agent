"""Gateway fast-path handler for Home Assistant AC climate controls.

This module intentionally avoids the LLM agent loop. It supports both the
explicit slash command (`/ac on`, `/ac off`) and a tiny strict natural-language
classifier for messages like "turn on AC" / "turn off AC".
"""

from __future__ import annotations

import re
import time
from typing import Any

from gateway.light_command import _ha_request


_AC_ENTITY_ID = "climate.ac_lounge"
_AC_LABEL = "AC"

_STATE_ALIASES = {
    "on": "on",
    "off": "off",
    "1": "on",
    "0": "off",
    "true": "on",
    "false": "off",
    "yes": "on",
    "no": "off",
}

_ON_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"^(?:please\s+)?turn\s+(?:the\s+)?(?:ac|a/c|air\s*con(?:ditioner)?|air\s*conditioning)\s+on[.!?\s]*$", re.I),
    re.compile(r"^(?:please\s+)?turn\s+on\s+(?:the\s+)?(?:ac|a/c|air\s*con(?:ditioner)?|air\s*conditioning)[.!?\s]*$", re.I),
    re.compile(r"^(?:ac|a/c|air\s*con(?:ditioner)?|air\s*conditioning)\s+on[.!?\s]*$", re.I),
)

_OFF_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"^(?:please\s+)?turn\s+(?:the\s+)?(?:ac|a/c|air\s*con(?:ditioner)?|air\s*conditioning)\s+off[.!?\s]*$", re.I),
    re.compile(r"^(?:please\s+)?turn\s+off\s+(?:the\s+)?(?:ac|a/c|air\s*con(?:ditioner)?|air\s*conditioning)[.!?\s]*$", re.I),
    re.compile(r"^(?:ac|a/c|air\s*con(?:ditioner)?|air\s*conditioning)\s+off[.!?\s]*$", re.I),
)


def parse_ac_natural_language(text: str) -> str | None:
    """Return desired state for strict natural-language AC commands, else None."""
    raw = " ".join((text or "").strip().split())
    if not raw or raw.startswith("/"):
        return None
    if any(pattern.match(raw) for pattern in _ON_PATTERNS):
        return "on"
    if any(pattern.match(raw) for pattern in _OFF_PATTERNS):
        return "off"
    return None


def _parse_ac_args(raw_args: str) -> tuple[str | None, str | None]:
    """Return (desired_state, error)."""
    args = " ".join((raw_args or "").strip().lower().replace("_", " ").replace("-", " ").split())
    if not args:
        return None, "Usage: /ac on or /ac off"
    if args in {"help", "-h", "--help", "?"}:
        return None, "Usage: /ac on or /ac off\nNatural language also works: turn on AC / turn off AC"
    desired = _STATE_ALIASES.get(args)
    if desired is None:
        return None, "Usage: /ac on or /ac off"
    return desired, None


def _state(entity_id: str = _AC_ENTITY_ID) -> str | None:
    payload = _ha_request("/api/states/" + entity_id)
    if isinstance(payload, dict):
        state = payload.get("state")
        return str(state) if state is not None else None
    return None


def _call_ac_service(desired_state: str) -> None:
    service = "turn_on" if desired_state == "on" else "turn_off"
    _ha_request(f"/api/services/climate/{service}", {"entity_id": _AC_ENTITY_ID})


def _is_verified(desired_state: str, actual_state: str | None) -> bool:
    if desired_state == "off":
        return actual_state == "off"
    return actual_state not in {None, "off", "unavailable", "unknown"}


async def handle_ac_command(event: Any, desired_state: str | None = None) -> str:
    """Handle AC control without entering the agent loop."""
    if desired_state is None:
        desired_state, error = _parse_ac_args(event.get_command_args() or "")
        if error:
            return error
    if desired_state not in {"on", "off"}:
        return "Usage: /ac on or /ac off"

    try:
        before = _state()
        if before in {None, "unavailable", "unknown"}:
            return f"I couldn't control {_AC_LABEL} because {_AC_ENTITY_ID} is {before or 'missing'}."

        _call_ac_service(desired_state)
        time.sleep(1.0)
        after = _state()

        if _is_verified(desired_state, after):
            state_word = "on" if desired_state == "on" else "off"
            return f"Done — {_AC_LABEL} is {state_word}."
        return f"I sent {_AC_LABEL} {desired_state}, but HA now reports {after or 'missing'}."
    except Exception as exc:
        return f"/ac failed: {exc}"
