"""Short-lived streaming search intent cache.

The intent cache is deliberately small and sanitized: it stores only title and
provider/country option metadata needed to let WhatsApp or Home Assistant select
one of the options produced by a prior search. It never stores API keys or raw
external-provider payloads.
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from hermes_constants import get_hermes_home

INTENT_TTL_SECONDS = 15 * 60
_INTENT_PATH = get_hermes_home() / "cache" / "streaming_intents.json"


def _now() -> float:
    return time.time()


def _load(path: Path | None = None) -> dict[str, Any]:
    target = path or _INTENT_PATH
    try:
        payload = json.loads(target.read_text())
    except (OSError, json.JSONDecodeError):
        return {"intents": {}}
    if not isinstance(payload, dict):
        return {"intents": {}}
    intents = payload.get("intents")
    if not isinstance(intents, dict):
        payload["intents"] = {}
    return payload


def _save(payload: dict[str, Any], path: Path | None = None) -> None:
    target = path or _INTENT_PATH
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_suffix(".tmp")
        tmp.write_text(json.dumps(payload, ensure_ascii=False))
        tmp.replace(target)
    except OSError:
        # Intent state is a convenience. Callers should still return the search
        # response even if cache persistence is temporarily unavailable.
        pass


def _is_expired(intent: dict[str, Any], now: float | None = None) -> bool:
    expires_at = float(intent.get("expires_at_epoch") or 0)
    return expires_at <= (now or _now())


def _prune(payload: dict[str, Any], now: float | None = None) -> dict[str, Any]:
    ts = now or _now()
    intents = payload.setdefault("intents", {})
    if isinstance(intents, dict):
        for intent_id, intent in list(intents.items()):
            if not isinstance(intent, dict) or _is_expired(intent, ts):
                intents.pop(intent_id, None)
    return payload


def store_intent(intent: dict[str, Any], *, ttl_seconds: int = INTENT_TTL_SECONDS) -> dict[str, Any]:
    """Persist a sanitized search intent and return the stored copy."""
    stored = json.loads(json.dumps(intent, ensure_ascii=False))
    now = _now()
    stored["created_at_epoch"] = now
    stored["expires_at_epoch"] = now + max(1, int(ttl_seconds or INTENT_TTL_SECONDS))
    payload = _prune(_load(), now)
    payload.setdefault("intents", {})[stored["intent_id"]] = stored
    _save(payload)
    return stored


def get_intent(intent_id: str) -> dict[str, Any] | None:
    if not intent_id:
        return None
    payload = _prune(_load())
    intent = payload.get("intents", {}).get(intent_id)
    _save(payload)
    if not isinstance(intent, dict) or _is_expired(intent):
        return None
    return intent


def select_option(intent_id: str, option_id: str) -> dict[str, Any]:
    """Return canonical watch intent for a selected option.

    Raises ValueError with stable messages for API/command callers to translate
    into user-facing responses.
    """
    intent = get_intent(intent_id)
    if not intent:
        raise ValueError("streaming_intent_not_found_or_expired")
    for option in intent.get("options") or []:
        if isinstance(option, dict) and option.get("option_id") == option_id:
            return {
                "intent_id": intent_id,
                "option_id": option_id,
                "title": intent.get("selected_title") or {},
                "selection": option,
                "readiness": build_readiness(),
            }
    raise ValueError("streaming_option_not_found")


def build_readiness() -> dict[str, Any]:
    """Return current stage readiness for the decoupled v1 implementation."""
    return {
        "search": {"ready": True},
        "selection": {"ready": True},
        "vpn": {"ready": False, "configured": False, "blocked_by": ["vpn_adapter_not_implemented"]},
        "router": {"ready": False, "configured": None, "blocked_by": ["manual_router_setup_not_confirmed"]},
        "app_launch": {
            "ready": True,
            "method": "media_player.select_source",
            "note": "Existing Control Hub app buttons use media_player.select_source; live API orchestration still dry-runs only.",
        },
        "hard_quit": {
            "ready": False,
            "blocked_by": ["media_player_has_no_hard_quit", "remote_sequence_not_verified"],
        },
        "deeplink": {"ready": False, "required_for_v1": False, "blocked_by": ["deeplink_adapter_not_implemented"]},
    }
