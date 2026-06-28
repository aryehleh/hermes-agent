"""Gateway fast-path handler for /watch dry-run selection."""

from __future__ import annotations

import re
from typing import Any

from gateway.streaming_intents import build_readiness, select_option
from gateway.streaming_command import _load_state, _session_key_from_event

_NUMBER_RE = re.compile(r"^\s*(\d+)\s*$")


def _format_readiness_status() -> str:
    readiness = build_readiness()
    lines = ["Watch readiness:"]
    for stage, payload in readiness.items():
        ready = bool(payload.get("ready")) if isinstance(payload, dict) else False
        icon = "✅" if ready else "⛔"
        blockers = payload.get("blocked_by") if isinstance(payload, dict) else None
        suffix = f" — {', '.join(blockers)}" if blockers else ""
        lines.append(f"{icon} {stage}{suffix}")
    lines.extend(["", "Live execution is not enabled yet; /watch <number> is a dry-run selection."])
    return "\n".join(lines)


def _option_id_for_number(session_key: str, number: int) -> tuple[dict[str, Any], dict[str, Any]]:
    state = _load_state()
    payload = state.get(session_key)
    if not isinstance(payload, dict):
        raise ValueError("No saved /stream results. Use /stream <movie or show> first.")
    options = payload.get("options") or []
    if not isinstance(options, list) or not options:
        raise ValueError("No saved /stream results. Use /stream <movie or show> first.")
    idx = number - 1
    if idx < 0 or idx >= len(options):
        raise ValueError(f"Pick a number between 1 and {len(options)} from the last /stream result.")
    option = options[idx]
    if not isinstance(option, dict) or not option.get("option_id"):
        raise ValueError("That saved /stream result is too old. Use /stream <title> again.")
    return payload, option


async def handle_watch_command(event: Any, session_key: str | None = None) -> str:
    """Handle `/watch status` or `/watch <number>` without entering the agent loop."""
    args = (event.get_command_args() or "").strip()
    if not args:
        return "Usage: /watch <number> or /watch status"
    if args.lower() in {"status", "readiness", "ready"}:
        return _format_readiness_status()
    if args.lower() in {"cancel", "reset"}:
        return "No active watch execution is running. Use /stream <title> to start a new selection."

    match = _NUMBER_RE.match(args)
    if not match:
        return "Usage: /watch <number> or /watch status"

    key = session_key or _session_key_from_event(event)
    try:
        stream_payload, option = _option_id_for_number(key, int(match.group(1)))
        watch_intent = select_option(str(stream_payload.get("intent_id") or ""), str(option.get("option_id") or ""))
    except ValueError as exc:
        message = str(exc)
        if message == "streaming_intent_not_found_or_expired":
            return "That /stream selection expired. Use /stream <title> again."
        if message == "streaming_option_not_found":
            return "That option no longer exists. Use /stream <title> again."
        return message

    title = watch_intent.get("title") or {}
    selection = watch_intent.get("selection") or {}
    title_name = title.get("name") or title.get("title") or stream_payload.get("title") or "Selected title"
    flag = selection.get("flag") or ""
    country = selection.get("country_name") or selection.get("country") or selection.get("country_code") or ""
    provider = selection.get("provider") or "provider"
    return "\n".join([
        f"Selected: {title_name}",
        f"Option: {provider} — {flag} {country}".strip(),
        "",
        "Dry run only for now:",
        "1. Validate selection ✅",
        f"2. Would switch VPN to {selection.get('country_proton') or country} ⛔ not implemented yet",
        f"3. Would launch {provider} via media_player.select_source ✅ existing Control Hub path",
        "4. Would hard-quit/refresh first ⛔ not verified; media_player has no hard-quit",
    ])
