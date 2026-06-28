"""Gateway fast-path handler for /stream availability lookups.

This module intentionally avoids the LLM agent loop: slash command text goes
straight to TMDb via tools.streaming_search_tool and returns a deterministic
WhatsApp-friendly top-five list.
"""

from __future__ import annotations

import json
import re
from typing import Any

from hermes_constants import get_hermes_home
from gateway.streaming_payload import build_streaming_search_payload, format_option_page, title_suffix
from tools.streaming_search_tool import streaming_search_tool


_PLATFORM_RANK = {
    "netflix": 0,
    "hbo max": 1,
    "max": 1,
    "hulu": 2,
    "prime video": 3,
    "amazon prime video": 3,
    "bbc iplayer": 4,
    "apple tv": 5,
    "apple tv+": 5,
    "apple tv plus": 5,
    "disney plus": 6,
    "disney+": 6,
}

_GEO_RANK = {
    "IL": 0,
    "US": 1,
    "GB": 2,
    "UK": 2,
    # Western Europe
    "NL": 3,
    "DE": 3,
    "FR": 3,
    "ES": 3,
    "IT": 3,
    "BE": 3,
    "CH": 3,
    "SE": 3,
    "DK": 3,
    "NO": 3,
    "FI": 3,
    "AT": 3,
    "IE": 3,
    "PT": 3,
    "LU": 3,
    # Australasia
    "AU": 4,
    "NZ": 4,
    # Asia
    "IN": 5,
    "JP": 5,
    "SG": 5,
    "HK": 5,
    "KR": 5,
    "TH": 5,
    "MY": 5,
    "PH": 5,
    "TW": 5,
    "ID": 5,
}

_COUNTRY_LABELS = {
    "IL": "Israel",
    "US": "US",
    "GB": "UK",
    "UK": "UK",
    "NL": "Netherlands",
    "DE": "Germany",
    "FR": "France",
    "ES": "Spain",
    "IT": "Italy",
    "BE": "Belgium",
    "CH": "Switzerland",
    "SE": "Sweden",
    "DK": "Denmark",
    "NO": "Norway",
    "FI": "Finland",
    "AT": "Austria",
    "IE": "Ireland",
    "PT": "Portugal",
    "LU": "Luxembourg",
    "AU": "Australia",
    "NZ": "New Zealand",
    "IN": "India",
    "JP": "Japan",
    "SG": "Singapore",
    "HK": "Hong Kong",
    "KR": "South Korea",
    "TH": "Thailand",
    "MY": "Malaysia",
    "PH": "Philippines",
    "TW": "Taiwan",
    "ID": "Indonesia",
}

_COUNTRY_FLAGS = {
    "IL": "🇮🇱",
    "US": "🇺🇸",
    "GB": "🇬🇧",
    "UK": "🇬🇧",
    "NL": "🇳🇱",
    "DE": "🇩🇪",
    "FR": "🇫🇷",
    "ES": "🇪🇸",
    "IT": "🇮🇹",
    "BE": "🇧🇪",
    "CH": "🇨🇭",
    "SE": "🇸🇪",
    "DK": "🇩🇰",
    "NO": "🇳🇴",
    "FI": "🇫🇮",
    "AT": "🇦🇹",
    "IE": "🇮🇪",
    "PT": "🇵🇹",
    "LU": "🇱🇺",
    "AU": "🇦🇺",
    "NZ": "🇳🇿",
    "IN": "🇮🇳",
    "JP": "🇯🇵",
    "SG": "🇸🇬",
    "HK": "🇭🇰",
    "KR": "🇰🇷",
    "TH": "🇹🇭",
    "MY": "🇲🇾",
    "PH": "🇵🇭",
    "TW": "🇹🇼",
    "ID": "🇮🇩",
}

_ACCESS_RANK = {
    "flatrate": 0,
    "free": 1,
    "ads": 2,
    "rent": 3,
    "buy": 4,
}

_ACCESS_LABELS = {
    "flatrate": "included / flatrate",
    "free": "free",
    "ads": "ads",
    "rent": "rent",
    "buy": "buy",
}

_PAGE_SIZE = 5
_MORE_RE = re.compile(r"^(?:more|more please|next|next five|show more)[.!?\s]*$", re.IGNORECASE)
_STATE_PATH = get_hermes_home() / "cache" / "streaming_command_state.json"


def is_stream_more_request(text: str) -> bool:
    """Return True for the plain-text pagination follow-up advertised by /stream."""
    return bool(_MORE_RE.match((text or "").strip()))


def _session_key_from_event(event: Any) -> str:
    source = getattr(event, "source", None)
    if source is None:
        return "default"
    platform = getattr(getattr(source, "platform", None), "value", None) or str(getattr(source, "platform", ""))
    chat_id = getattr(source, "chat_id", None) or ""
    thread_id = getattr(source, "thread_id", None) or ""
    user_id = getattr(source, "user_id", None) or ""
    return ":".join(str(part) for part in (platform, chat_id, thread_id, user_id) if part) or "default"


def _load_state() -> dict[str, Any]:
    try:
        return json.loads(_STATE_PATH.read_text())
    except (OSError, json.JSONDecodeError):
        return {}


def _save_state(state: dict[str, Any]) -> None:
    try:
        _STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
        tmp = _STATE_PATH.with_suffix(".tmp")
        tmp.write_text(json.dumps(state))
        tmp.replace(_STATE_PATH)
    except OSError:
        # Pagination state is a convenience; the initial /stream result should
        # still succeed even if the cache directory is temporarily unavailable.
        pass


def has_stream_more_state(session_key: str | None) -> bool:
    key = session_key or "default"
    payload = _load_state().get(key)
    return isinstance(payload, dict) and bool(payload.get("options"))


def _store_stream_state(session_key: str | None, payload: dict[str, Any]) -> None:
    key = session_key or "default"
    state = _load_state()
    state[key] = payload
    _save_state(state)


def _platform_key(name: str) -> str:
    return " ".join((name or "").lower().replace("/", " ").split())


def _platform_rank(name: str) -> int:
    key = _platform_key(name)
    if key in _PLATFORM_RANK:
        return _PLATFORM_RANK[key]
    if "netflix" in key:
        return 0
    if key in {"hbo", "hbo go"} or "hbo max" in key or key == "max":
        return 1
    if "hulu" in key:
        return 2
    if "prime" in key:
        return 3
    if "iplayer" in key:
        return 4
    if "apple tv" in key:
        return 5
    if "disney" in key:
        return 6
    return 999


def _is_ranked_platform(name: str) -> bool:
    return _platform_rank(name) < 999


def _geo_rank(country_code: str) -> int:
    return _GEO_RANK.get((country_code or "").upper(), 99)


def _country_label(country_code: str) -> str:
    code = (country_code or "").upper()
    return _COUNTRY_LABELS.get(code, code)


def _country_flag(country_code: str) -> str:
    code = (country_code or "").upper()
    return _COUNTRY_FLAGS.get(code, "")


def _access_label(availability: Any) -> str:
    values = availability if isinstance(availability, list) else [availability]
    clean = [str(v).lower() for v in values if v]
    if not clean:
        return "availability unknown"
    clean.sort(key=lambda v: _ACCESS_RANK.get(v, 99))
    return " / ".join(_ACCESS_LABELS.get(v, v) for v in clean)


def _access_rank(availability: Any) -> int:
    values = availability if isinstance(availability, list) else [availability]
    ranks = [_ACCESS_RANK.get(str(v).lower(), 99) for v in values if v]
    return min(ranks) if ranks else 99


def _flatten_ranked_options(provider_payload: dict[str, Any], limit: int | None = _PAGE_SIZE) -> list[dict[str, Any]]:
    options: list[dict[str, Any]] = []
    providers = provider_payload.get("providers") or {}

    if isinstance(providers, dict):
        for country_code, entries in providers.items():
            if not isinstance(entries, list):
                continue
            for entry in entries:
                if not isinstance(entry, dict):
                    continue
                provider_name = str(entry.get("provider_name") or entry.get("name") or "").strip()
                if not provider_name or not _is_ranked_platform(provider_name):
                    continue
                availability = entry.get("availability") or entry.get("types") or []
                options.append(_ranked_option(provider_name, str(country_code), availability))
    elif isinstance(providers, list):
        # tools.streaming_search_tool.providers() returns the normalized shape:
        # [{name, provider_ids, countries: [{code, name, types}]}]. The gateway
        # fast path must consume that real shape, not only test fixtures grouped
        # by country.
        for provider in providers:
            if not isinstance(provider, dict):
                continue
            provider_name = str(provider.get("name") or provider.get("provider_name") or "").strip()
            if not provider_name or not _is_ranked_platform(provider_name):
                continue
            countries = provider.get("countries") or []
            if not isinstance(countries, list):
                continue
            for country in countries:
                if not isinstance(country, dict):
                    continue
                country_code = str(country.get("code") or country.get("country_code") or "").upper()
                if not country_code:
                    continue
                availability = country.get("types") or country.get("availability") or []
                options.append(_ranked_option(provider_name, country_code, availability))

    options.sort(key=lambda item: item["_sort"])
    return options[:limit] if limit is not None else options


def _ranked_option(provider_name: str, country_code: str, availability: Any) -> dict[str, Any]:
    return {
        "provider": provider_name,
        "country_code": str(country_code).upper(),
        "country": _country_label(str(country_code)),
        "flag": _country_flag(str(country_code)),
        "access": _access_label(availability),
        "_sort": (
            _geo_rank(str(country_code)),
            _platform_rank(provider_name),
            _access_rank(availability),
            _country_label(str(country_code)),
            provider_name,
        ),
    }


def _title_from_result(result: dict[str, Any]) -> str:
    return str(result.get("title") or result.get("name") or result.get("original_title") or "Unknown title")


def _format_option_page(
    *,
    title: str,
    suffix: str,
    options: list[dict[str, Any]],
    start: int,
    empty_message: str,
) -> str:
    page = options[start:start + _PAGE_SIZE]
    heading = "Top 5 options for your setup:" if start == 0 else f"Options {start + 1}-{start + len(page)} for your setup:"
    lines = [f"{title}{suffix}", "", heading]
    if not page:
        lines.append(empty_message)
    else:
        for idx, option in enumerate(page, start + 1):
            flag = str(option.get("flag") or "").strip()
            country = str(option.get("country") or option.get("country_code") or "").strip()
            provider = str(option.get("provider") or "").strip()
            country_text = f"{flag} {country}" if flag else country
            lines.append(f"{idx}. {provider} — {country_text}")

    if start + _PAGE_SIZE < len(options):
        lines.extend(["", "Say “more” for the next five options"])
    elif start > 0 and page:
        lines.extend(["", "No more options after this."])
    return "\n".join(lines)


def _format_stream_response(
    query: str,
    title_result: dict[str, Any],
    provider_payload: dict[str, Any],
    session_key: str | None = None,
) -> str:
    title_payload = provider_payload.get("title") or title_result
    title = _title_from_result(title_payload)
    media_type = str(title_payload.get("media_type") or title_result.get("media_type") or "title").upper()
    if media_type == "TV":
        media_type = "TV"
    elif media_type == "MOVIE":
        media_type = "Movie"
    year = title_payload.get("year") or title_result.get("year") or ""
    suffix = f" ({media_type}, {year})" if year else f" ({media_type})"

    options = _flatten_ranked_options(provider_payload, limit=None)
    _store_stream_state(session_key, {
        "query": query,
        "title": title,
        "suffix": suffix,
        "options": options,
        "next_start": _PAGE_SIZE,
    })
    return _format_option_page(
        title=title,
        suffix=suffix,
        options=options,
        start=0,
        empty_message="No matches found on your ranked platforms for this title.",
    )


async def handle_stream_command(event: Any, session_key: str | None = None) -> str:
    """Handle `/stream <movie or show>` without entering the agent loop."""
    query = (event.get_command_args() or "").strip()
    if not query:
        return "Usage: /stream <movie or show>"

    payload = build_streaming_search_payload(
        query,
        limit=_PAGE_SIZE,
        include_all_options=True,
        search_fn=streaming_search_tool,
    )
    if not payload.get("ok"):
        if payload.get("error") == "no_tmdb_result":
            return f"No TMDb result found for: {query}"
        if payload.get("error") == "missing_tmdb_id_or_media_type":
            return f"Found a result for {query}, but it was missing a usable TMDb id/media type."
        return f"Streaming lookup failed for {query}: {payload.get('error') or 'unknown error'}"

    title, suffix = title_suffix(payload.get("selected_title") or {})
    options = payload.get("all_options") or payload.get("options") or []
    _store_stream_state(session_key or _session_key_from_event(event), {
        "query": query,
        "intent_id": payload.get("intent_id"),
        "title": title,
        "suffix": suffix,
        "selected_title": payload.get("selected_title") or {},
        "options": options,
        "next_start": _PAGE_SIZE,
    })
    return format_option_page(
        title=title,
        suffix=suffix,
        options=options,
        start=0,
        empty_message="No matches found on your ranked platforms for this title.",
    )


async def handle_stream_more(event: Any, session_key: str | None = None) -> str | None:
    """Return the next saved /stream page for this chat, or None if absent."""
    key = session_key or _session_key_from_event(event)
    state = _load_state()
    payload = state.get(key)
    if not isinstance(payload, dict):
        return None
    options = payload.get("options") or []
    if not isinstance(options, list):
        return None
    start = int(payload.get("next_start") or 0)
    if start >= len(options):
        return "No more streaming options saved for that title. Try /stream <title> again."
    response = _format_option_page(
        title=str(payload.get("title") or "Streaming options"),
        suffix=str(payload.get("suffix") or ""),
        options=options,
        start=start,
        empty_message="No more streaming options saved for that title. Try /stream <title> again.",
    )
    payload["next_start"] = start + _PAGE_SIZE
    state[key] = payload
    _save_state(state)
    return response
