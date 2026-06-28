"""Shared streaming search payload builder for WhatsApp and API routes."""

from __future__ import annotations

import hashlib
import json
import time
from typing import Any, Callable

from gateway.streaming_intents import INTENT_TTL_SECONDS, store_intent
from tools.streaming_search_tool import streaming_search_tool

PAGE_SIZE = 5

PLATFORM_RANK = {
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

GEO_RANK = {
    "IL": 0,
    "US": 1,
    "GB": 2,
    "UK": 2,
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
    "AU": 4,
    "NZ": 4,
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

COUNTRY_LABELS = {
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

COUNTRY_NAMES = {
    **COUNTRY_LABELS,
    "US": "United States",
    "GB": "United Kingdom",
    "UK": "United Kingdom",
}

COUNTRY_FLAGS = {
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

ACCESS_RANK = {"flatrate": 0, "free": 1, "ads": 2, "rent": 3, "buy": 4}
ACCESS_LABELS = {"flatrate": "included / flatrate", "free": "free", "ads": "ads", "rent": "rent", "buy": "buy"}

SearchFn = Callable[..., str]


def platform_key(name: str) -> str:
    return " ".join((name or "").lower().replace("/", " ").split())


def platform_rank(name: str) -> int:
    key = platform_key(name)
    if key in PLATFORM_RANK:
        return PLATFORM_RANK[key]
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


def country_label(country_code: str) -> str:
    code = (country_code or "").upper()
    return COUNTRY_LABELS.get(code, code)


def country_name(country_code: str) -> str:
    code = (country_code or "").upper()
    return COUNTRY_NAMES.get(code, country_label(code))


def country_flag(country_code: str) -> str:
    code = (country_code or "").upper()
    return COUNTRY_FLAGS.get(code, "")


def _geo_rank(country_code: str) -> int:
    return GEO_RANK.get((country_code or "").upper(), 99)


def _access_label(availability: Any) -> str:
    values = availability if isinstance(availability, list) else [availability]
    clean = [str(v).lower() for v in values if v]
    if not clean:
        return "availability unknown"
    clean.sort(key=lambda v: ACCESS_RANK.get(v, 99))
    return " / ".join(ACCESS_LABELS.get(v, v) for v in clean)


def _access_rank(availability: Any) -> int:
    values = availability if isinstance(availability, list) else [availability]
    ranks = [ACCESS_RANK.get(str(v).lower(), 99) for v in values if v]
    return min(ranks) if ranks else 99


def title_from_result(result: dict[str, Any]) -> str:
    return str(result.get("title") or result.get("name") or result.get("original_title") or "Unknown title")


def _media_type_label(media_type: str) -> str:
    media = str(media_type or "title").upper()
    if media == "TV":
        return "TV"
    if media == "MOVIE":
        return "Movie"
    return media.title()


def _ranked_option(provider_name: str, country_code: str, availability: Any, *, provider_ids: list[int] | None = None) -> dict[str, Any]:
    code = str(country_code).upper()
    return {
        "provider": provider_name,
        "provider_key": platform_key(provider_name).replace(" ", "_"),
        "provider_ids": provider_ids or [],
        "country_code": code,
        "country": country_label(code),
        "country_name": country_name(code),
        "country_proton": country_name(code),
        "flag": country_flag(code),
        "access": _access_label(availability),
        "access_types": availability if isinstance(availability, list) else ([availability] if availability else []),
        "executable": False,
        "execution_blockers": ["vpn_adapter_not_implemented", "watch_orchestrator_live_execution_not_enabled"],
        "_sort": (_geo_rank(code), platform_rank(provider_name), _access_rank(availability), country_label(code), provider_name),
    }


def flatten_ranked_options(provider_payload: dict[str, Any], limit: int | None = PAGE_SIZE) -> list[dict[str, Any]]:
    options: list[dict[str, Any]] = []
    providers = provider_payload.get("providers") or {}

    if isinstance(providers, dict):
        for code, entries in providers.items():
            if not isinstance(entries, list):
                continue
            for entry in entries:
                if not isinstance(entry, dict):
                    continue
                provider_name = str(entry.get("provider_name") or entry.get("name") or "").strip()
                if not provider_name or platform_rank(provider_name) >= 999:
                    continue
                options.append(_ranked_option(provider_name, str(code), entry.get("availability") or entry.get("types") or []))
    elif isinstance(providers, list):
        for provider in providers:
            if not isinstance(provider, dict):
                continue
            provider_name = str(provider.get("name") or provider.get("provider_name") or "").strip()
            if not provider_name or platform_rank(provider_name) >= 999:
                continue
            provider_ids = [int(pid) for pid in (provider.get("provider_ids") or []) if isinstance(pid, int) or str(pid).isdigit()]
            countries = provider.get("countries") or []
            if not isinstance(countries, list):
                continue
            for country in countries:
                if not isinstance(country, dict):
                    continue
                code = str(country.get("code") or country.get("country_code") or "").upper()
                if not code:
                    continue
                options.append(_ranked_option(provider_name, code, country.get("types") or country.get("availability") or [], provider_ids=provider_ids))

    options.sort(key=lambda item: item["_sort"])
    for idx, option in enumerate(options, start=1):
        option["rank"] = idx
        option.pop("_sort", None)
    return options[:limit] if limit is not None else options


def _stable_id(prefix: str, *parts: Any) -> str:
    digest = hashlib.sha1("|".join(str(p) for p in parts).encode("utf-8")).hexdigest()[:12]
    return f"{prefix}_{digest}"


def _parse_tool_json(raw: str) -> dict[str, Any]:
    payload = json.loads(raw)
    if payload.get("success") is False:
        raise ValueError(str(payload.get("error") or "streaming_search_failed"))
    return payload


def build_streaming_search_payload(
    query: str,
    *,
    tmdb_id: int | None = None,
    media_type: str | None = None,
    start: int = 0,
    limit: int = PAGE_SIZE,
    include_all_options: bool = False,
    search_fn: SearchFn | None = None,
    store: bool = True,
) -> dict[str, Any]:
    """Build the shared sanitized streaming result payload."""
    search_impl = search_fn or streaming_search_tool
    clean_query = (query or "").strip()
    if not clean_query:
        raise ValueError("query_required")
    page_limit = max(1, min(int(limit or PAGE_SIZE), 50))
    page_start = max(0, int(start or 0))

    title_candidates: list[dict[str, Any]] = []
    if tmdb_id is not None and media_type:
        selected = {"tmdb_id": int(tmdb_id), "media_type": media_type, "title": clean_query}
    else:
        search_payload = _parse_tool_json(search_impl(clean_query, limit=5))
        results = search_payload.get("results") or []
        if not results:
            return {"ok": False, "query": clean_query, "error": "no_tmdb_result", "title_candidates": [], "options": []}
        selected = results[0]
        tmdb_id = selected.get("tmdb_id") or selected.get("id")
        media_type = selected.get("media_type")
        if not tmdb_id or media_type not in {"movie", "tv"}:
            return {"ok": False, "query": clean_query, "error": "missing_tmdb_id_or_media_type", "title_candidates": results, "options": []}
        title_candidates = results

    provider_payload = _parse_tool_json(search_impl(clean_query, tmdb_id=int(tmdb_id), media_type=media_type, limit=5))
    title_payload = provider_payload.get("title") or selected
    title_name = title_from_result(title_payload)
    year = title_payload.get("year") or selected.get("year") or ""
    selected_title = {
        "tmdb_id": int(tmdb_id),
        "media_type": media_type,
        "name": title_name,
        "title": title_name,
        "year": year,
        "poster_url": title_payload.get("poster_url") or selected.get("poster_url") or "",
    }
    if "title_candidates" not in locals():
        title_candidates = [selected_title]

    all_options = flatten_ranked_options(provider_payload, limit=None)
    intent_id = _stable_id("strm", clean_query.lower(), tmdb_id, media_type, int(time.time() // INTENT_TTL_SECONDS))
    for option in all_options:
        option["option_id"] = _stable_id("opt", intent_id, option.get("rank"), option.get("provider"), option.get("country_code"))

    page = all_options[page_start:page_start + page_limit]
    intent = {
        "intent_id": intent_id,
        "query": clean_query,
        "selected_title": selected_title,
        "options": all_options,
        "source": "tmdb_watch_providers",
    }
    if store:
        intent = store_intent(intent)

    return {
        "ok": True,
        "query": clean_query,
        "intent_id": intent_id,
        "source": "tmdb_watch_providers",
        "selected_title": selected_title,
        "title_candidates": title_candidates,
        "page": {
            "start": page_start,
            "limit": page_limit,
            "returned": len(page),
            "total_known": len(all_options),
            "has_more": page_start + page_limit < len(all_options),
            "next_start": page_start + page_limit if page_start + page_limit < len(all_options) else None,
        },
        "options": page if not include_all_options else all_options,
        "all_options": all_options if include_all_options else None,
        "expires_at_epoch": intent.get("expires_at_epoch"),
    }


def format_option_page(*, title: str, suffix: str, options: list[dict[str, Any]], start: int, empty_message: str) -> str:
    page = options[start:start + PAGE_SIZE]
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
    if start + PAGE_SIZE < len(options):
        lines.extend(["", "Say “more” for the next five options"])
    elif start > 0 and page:
        lines.extend(["", "No more options after this."])
    return "\n".join(lines)


def title_suffix(selected_title: dict[str, Any]) -> tuple[str, str]:
    title = title_from_result(selected_title)
    media_type = _media_type_label(str(selected_title.get("media_type") or "title"))
    year = selected_title.get("year") or ""
    suffix = f" ({media_type}, {year})" if year else f" ({media_type})"
    return title, suffix
