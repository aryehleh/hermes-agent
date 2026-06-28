"""Hermes-first streaming search tool.

This module keeps movie/TV search logic inside Hermes instead of Home Assistant.
Home Assistant should only be used later as an execution layer for final actions
such as connecting a VPN, opening an app, or controlling media devices.

Secrets are resolved at call time from environment variables or Doppler and are
never included in returned payloads.
"""

from __future__ import annotations

import json
import os
import subprocess
import urllib.parse
import urllib.request
from collections import defaultdict
from time import monotonic
from typing import Any, Dict, Iterable, List, Optional, Tuple


TMDB_BASE_URL = "https://api.themoviedb.org/3"
TMDB_IMAGE_BASE_URL = "https://image.tmdb.org/t/p/w342"
RAPIDAPI_STREAMING_BASE_URL = "https://streaming-availability.p.rapidapi.com"

RAPIDAPI_SERVICE_BY_TMDB_PROVIDER_ID = {
    8: "netflix",
    119: "prime",
    350: "apple",
    2: "apple",
    15: "hulu",
    337: "disney",
    38: "iplayer",
    1899: "max",
}

SECRET_CACHE_TTL_SECONDS = 3600
LOOKUP_CACHE_TTL_SECONDS = 300
_SECRET_CACHE: Dict[Tuple[str, ...], Tuple[float, Optional[str]]] = {}
_LOOKUP_CACHE: Dict[Tuple[Any, ...], Tuple[float, Dict[str, Any]]] = {}

SUBSCRIBED_PROVIDER_ALIASES: Dict[str, str] = {
    "netflix": "Netflix",
    "netflix basic with ads": "Netflix",
    "amazon prime video": "Prime Video",
    "prime video": "Prime Video",
    "amazon video": "Prime Video",
    "hulu": "Hulu",
    "apple tv": "Apple TV",
    "apple tv plus": "Apple TV+",
    "apple tv+": "Apple TV+",
    "bbc iplayer": "BBC iPlayer",
    "cellcom tv": "Cellcom TV",
    "סלקום tv": "Cellcom TV",
    "disney plus": "Disney+",
    "disney+": "Disney+",
    "hbo max": "Max",
    "max": "Max",
}

PROVIDER_SORT_ORDER = {
    "Netflix": 0,
    "Max": 1,
    "Hulu": 2,
    "Prime Video": 3,
    "BBC iPlayer": 4,
    "Apple TV": 5,
    "Apple TV+": 5,
    "Cellcom TV": 6,
    "Disney+": 7,
}

COUNTRY_NAMES = {
    "IL": "Israel",
    "US": "United States",
    "GB": "United Kingdom",
    "UK": "United Kingdom",
    "CA": "Canada",
    "IE": "Ireland",
    "ZA": "South Africa",
    "NZ": "New Zealand",
    "AU": "Australia",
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
    "IN": "India",
    "JP": "Japan",
    "SG": "Singapore",
    "HK": "Hong Kong",
    "KR": "South Korea",
}

_PRIORITY_COUNTRIES = {
    "IL": 0,
    "US": 1,
    "GB": 2,
    "UK": 2,
    "CA": 3,
    "IE": 3,
    "ZA": 3,
    "NZ": 4,
    "AU": 5,
    "NL": 6,
    "DE": 6,
    "FR": 6,
    "ES": 6,
    "IT": 6,
    "BE": 6,
    "CH": 6,
    "SE": 6,
    "DK": 6,
    "NO": 6,
    "FI": 6,
    "IN": 7,
    "JP": 7,
    "SG": 7,
    "HK": 7,
    "KR": 7,
}


class StreamingSearchError(RuntimeError):
    """Raised when a streaming lookup cannot be completed."""


def _normalize_provider_name(name: str) -> Optional[str]:
    key = " ".join((name or "").strip().lower().replace("/", " ").split())
    return SUBSCRIBED_PROVIDER_ALIASES.get(key)


def country_sort_key(country_code: str) -> Tuple[int, str]:
    code = (country_code or "").upper()
    return (_PRIORITY_COUNTRIES.get(code, 99), COUNTRY_NAMES.get(code, code))


def _country_name(country_code: str) -> str:
    code = (country_code or "").upper()
    return COUNTRY_NAMES.get(code, code)


def _year_from_date(value: str) -> str:
    if not value:
        return "unknown year"
    return value[:4] if len(value) >= 4 else value


def _get_secret_from_doppler(names: Iterable[str]) -> Optional[str]:
    """Return the first Doppler secret found, without logging or printing it."""
    for name in names:
        try:
            proc = subprocess.run(
                ["doppler", "secrets", "get", name, "--plain"],
                check=False,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                text=True,
                timeout=10,
            )
        except (OSError, subprocess.TimeoutExpired):
            return None
        if proc.returncode == 0:
            value = proc.stdout.strip()
            if value:
                return value
    return None


def resolve_secret(env_names: Iterable[str], doppler_names: Optional[Iterable[str]] = None) -> Optional[str]:
    """Resolve a secret from env first, then Doppler if available.

    Doppler process startup is slow relative to a chat UX, so successful and
    unsuccessful lookups are cached briefly in-process. Env vars still win and
    are checked every time so `/reload`/gateway restarts can override Doppler.
    """
    names = list(env_names)
    for name in names:
        value = os.getenv(name)
        if value:
            return value

    doppler_key = tuple(doppler_names or names)
    now = monotonic()
    cached = _SECRET_CACHE.get(doppler_key)
    if cached and now - cached[0] < SECRET_CACHE_TTL_SECONDS:
        return cached[1]

    value = _get_secret_from_doppler(list(doppler_key))
    _SECRET_CACHE[doppler_key] = (now, value)
    return value


def _looks_like_tmdb_bearer_token(value: str) -> bool:
    """Return True for TMDb v4 read-access-token-shaped credentials."""
    token = (value or "").strip()
    return token.startswith("eyJ") or token.count(".") >= 2 or len(token) > 80


def _cache_get(key: Tuple[Any, ...]) -> Optional[Dict[str, Any]]:
    cached = _LOOKUP_CACHE.get(key)
    if not cached:
        return None
    ts, value = cached
    if monotonic() - ts >= LOOKUP_CACHE_TTL_SECONDS:
        _LOOKUP_CACHE.pop(key, None)
        return None
    return json.loads(json.dumps(value))


def _cache_set(key: Tuple[Any, ...], value: Dict[str, Any]) -> Dict[str, Any]:
    _LOOKUP_CACHE[key] = (monotonic(), json.loads(json.dumps(value)))
    return value


def normalize_watch_providers(results_by_country: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Normalize TMDb watch/providers results to subscribed platforms only.

    Countries are never filtered out. Availability types are preserved per
    provider/country.
    """
    provider_countries: Dict[str, Dict[str, set]] = defaultdict(lambda: defaultdict(set))
    provider_ids: Dict[str, set] = defaultdict(set)
    provider_logos: Dict[str, str] = {}

    for country_code, country_payload in (results_by_country or {}).items():
        if not isinstance(country_payload, dict):
            continue
        code = (country_code or "").upper()
        for availability_type in ("flatrate", "free", "ads", "rent", "buy"):
            for provider in country_payload.get(availability_type) or []:
                canonical = _normalize_provider_name(provider.get("provider_name", ""))
                if not canonical:
                    continue
                provider_countries[canonical][code].add(availability_type)
                provider_ids[canonical].add(provider.get("provider_id"))
                if provider.get("logo_path") and canonical not in provider_logos:
                    provider_logos[canonical] = provider["logo_path"]

    normalized: List[Dict[str, Any]] = []
    for provider_name, countries in provider_countries.items():
        country_entries = [
            {"code": code, "name": _country_name(code), "types": sorted(types)}
            for code, types in countries.items()
        ]
        country_entries.sort(key=lambda item: country_sort_key(item["code"]))
        normalized.append(
            {
                "name": provider_name,
                "provider_ids": sorted(pid for pid in provider_ids[provider_name] if pid is not None),
                "logo_path": provider_logos.get(provider_name, ""),
                "countries": country_entries,
            }
        )

    normalized.sort(key=lambda provider: (PROVIDER_SORT_ORDER.get(provider["name"], 99), provider["name"]))
    return normalized


class StreamingSearchClient:
    """Client for TMDb-first streaming search.

    The default implementation performs live HTTP requests. Tests subclass it
    and override ``_tmdb_get`` so fixture tests never touch the network.
    """

    def __init__(self, tmdb_token: Optional[str] = None, rapidapi_key: Optional[str] = None):
        self.tmdb_token = tmdb_token or resolve_secret(
            ["TMDB_API_KEY", "TMDB_TOKEN", "THEMOVIEDB_API_KEY", "THE_MOVIE_DB_API_KEY"],
            ["TMDB_API_KEY", "TMDB_TOKEN", "THEMOVIEDB_API_KEY", "THE_MOVIE_DB_API_KEY"],
        )
        self.rapidapi_key = rapidapi_key or resolve_secret(
            ["RAPIDAPI_KEY", "STREAMING_API_KEY", "RAPID_API_KEY"],
            ["RAPIDAPI_KEY", "STREAMING_API_KEY", "RAPID_API_KEY"],
        )

    def _tmdb_get(self, path: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        if not self.tmdb_token:
            raise StreamingSearchError("TMDb credential not found in environment or Doppler")
        query = dict(params or {})
        headers = {"Accept": "application/json"}
        # TMDb supports both v3 API keys and v4 read-access tokens. Doppler may
        # store either under TMDB_API_KEY, so route token-looking credentials via
        # Authorization instead of the api_key query param.
        if _looks_like_tmdb_bearer_token(self.tmdb_token):
            headers["Authorization"] = f"Bearer {self.tmdb_token}"
        else:
            query["api_key"] = self.tmdb_token
        url = f"{TMDB_BASE_URL}{path}?{urllib.parse.urlencode(query)}"
        request = urllib.request.Request(url, headers=headers)
        try:
            with urllib.request.urlopen(request, timeout=20) as response:  # nosec B310: fixed TMDb base URL
                return json.loads(response.read().decode("utf-8"))
        except Exception as exc:  # pragma: no cover - live API failures are integration behavior
            raise StreamingSearchError(f"TMDb request failed for {path}: {exc}") from exc

    def _rapid_get(self, path: str) -> Dict[str, Any]:
        if not self.rapidapi_key:
            raise StreamingSearchError("RapidAPI credential not found in environment or Doppler")
        url = f"{RAPIDAPI_STREAMING_BASE_URL}{path}"
        request = urllib.request.Request(
            url,
            headers={
                "Accept": "application/json",
                "X-RapidAPI-Key": self.rapidapi_key,
                "X-RapidAPI-Host": "streaming-availability.p.rapidapi.com",
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=20) as response:  # nosec B310: fixed RapidAPI base URL
                return json.loads(response.read().decode("utf-8"))
        except Exception as exc:  # pragma: no cover - live API failures are integration behavior
            raise StreamingSearchError(f"RapidAPI streaming request failed for {path}: {exc}") from exc

    def search(self, query: str, limit: int = 5) -> Dict[str, Any]:
        limit = max(1, min(int(limit or 5), 10))
        cache_key = ("search", query.strip().lower(), limit)
        cached = _cache_get(cache_key)
        if cached is not None:
            return cached
        payload = self._tmdb_get("/search/multi", {"query": query, "include_adult": "false"})
        results: List[Dict[str, Any]] = []
        for item in payload.get("results") or []:
            media_type = item.get("media_type")
            if media_type not in {"movie", "tv"}:
                continue
            title = item.get("title") if media_type == "movie" else item.get("name")
            date = item.get("release_date") if media_type == "movie" else item.get("first_air_date")
            poster_path = item.get("poster_path") or ""
            results.append(
                {
                    "tmdb_id": item.get("id"),
                    "media_type": media_type,
                    "title": title or "Untitled",
                    "year": _year_from_date(date or ""),
                    "overview": item.get("overview") or "",
                    "poster_url": f"{TMDB_IMAGE_BASE_URL}{poster_path}" if poster_path else "",
                    "vote_average": item.get("vote_average"),
                }
            )
            if len(results) >= limit:
                break
        return _cache_set(cache_key, {"source": "tmdb", "query": query, "results": results})

    def providers(self, tmdb_id: int, media_type: str) -> Dict[str, Any]:
        if media_type not in {"movie", "tv"}:
            raise StreamingSearchError("media_type must be 'movie' or 'tv'")
        cache_key = ("providers", int(tmdb_id), media_type)
        cached = _cache_get(cache_key)
        if cached is not None:
            return cached
        payload = self._tmdb_get(f"/{media_type}/{int(tmdb_id)}/watch/providers")
        return _cache_set(cache_key, {
            "source": "tmdb_watch_providers",
            "tmdb_id": int(tmdb_id),
            "media_type": media_type,
            "providers": normalize_watch_providers(payload.get("results") or {}),
        })

    def deeplink(self, tmdb_id: int, media_type: str, country_code: str, provider_id: int) -> Dict[str, Any]:
        if media_type not in {"movie", "tv"}:
            raise StreamingSearchError("media_type must be 'movie' or 'tv'")
        service = RAPIDAPI_SERVICE_BY_TMDB_PROVIDER_ID.get(int(provider_id))
        if not service:
            raise StreamingSearchError(f"No RapidAPI service mapping for TMDb provider {provider_id}")

        country = (country_code or "").upper()
        cache_key = ("deeplink", int(tmdb_id), media_type, country, int(provider_id))
        cached = _cache_get(cache_key)
        if cached is not None:
            return cached

        rapid_type = "movie" if media_type == "movie" else "series"
        payload = self._rapid_get(f"/shows/{rapid_type}/{int(tmdb_id)}")
        options_by_country = payload.get("streamingOptions") or {}
        options_by_service = options_by_country.get((country_code or "").lower()) or {}
        options = options_by_service.get(service) or []
        first = options[0] if options else {}
        link = first.get("link") or ""
        return _cache_set(cache_key, {
            "source": "rapidapi_streaming_availability",
            "tmdb_id": int(tmdb_id),
            "media_type": media_type,
            "country_code": country,
            "provider_id": int(provider_id),
            "link": link,
            "availability_type": first.get("type") or "unknown",
        })


def build_chat_summary(payload: Dict[str, Any], max_results: int = 5) -> str:
    """Build a compact WhatsApp-friendly summary for search results/providers/deeplinks."""
    if payload.get("source") == "rapidapi_streaming_availability":
        link = payload.get("link")
        if link:
            return f"Watch link found for {payload.get('country_code')} via RapidAPI Streaming Availability: {link}"
        return f"No direct watch link found for {payload.get('country_code')} via RapidAPI Streaming Availability."

    if "results" in payload:
        results = list(payload.get("results") or [])[:max_results]
        if not results:
            return f"No TMDb matches found for {payload.get('query', 'that title')}."
        lines = [f"Found {len(results)} matches for {payload.get('query', 'your search')}:"]
        for idx, item in enumerate(results, 1):
            overview = (item.get("overview") or "").strip()
            if len(overview) > 90:
                overview = overview[:87].rstrip() + "..."
            line = f"{idx}. {item.get('title')} ({item.get('year')}) — {item.get('media_type')}"
            if overview:
                line += f" — {overview}"
            lines.append(line)
        lines.append("Reply with a number and I’ll check your subscribed streaming services/geos.")
        return "\n".join(lines)

    providers = payload.get("providers") or []
    if not providers:
        return "No availability found on your subscribed platforms via TMDb watch/providers."
    lines = ["Available on your subscribed platforms:"]
    for provider in providers[:max_results]:
        countries = provider.get("countries") or []
        country_bits = []
        for country in countries[:12]:
            types = "/".join(country.get("types") or [])
            country_bits.append(f"{country.get('name')} ({types})")
        suffix = ""
        if len(countries) > 12:
            suffix = f" +{len(countries) - 12} more"
        lines.append(f"- {provider.get('name')}: {', '.join(country_bits)}{suffix}")
    lines.append("Source: TMDb watch/providers. Home Assistant not used yet.")
    return "\n".join(lines)


def streaming_search_tool(
    query: str,
    tmdb_id: Optional[int] = None,
    media_type: Optional[str] = None,
    country_code: Optional[str] = None,
    provider_id: Optional[int] = None,
    limit: int = 5,
) -> str:
    """Tool handler: search titles, fetch providers, or fetch a selected deeplink."""
    try:
        client = StreamingSearchClient()
        if tmdb_id is not None and media_type and country_code and provider_id is not None:
            payload = client.deeplink(int(tmdb_id), media_type, country_code, int(provider_id))
        elif tmdb_id is not None and media_type:
            payload = client.providers(int(tmdb_id), media_type)
        else:
            payload = client.search(query, limit=limit)
        payload["summary"] = build_chat_summary(payload, max_results=min(limit or 5, 5))
        return json.dumps({"success": True, **payload}, ensure_ascii=False)
    except Exception as exc:
        return json.dumps({"success": False, "error": str(exc)}, ensure_ascii=False)


def _check_streaming_available() -> bool:
    return True


STREAMING_SEARCH_SCHEMA = {
    "name": "streaming_search",
    "description": (
        "Hermes-first WhatsApp-friendly movie/TV streaming lookup. Search TMDb for a title "
        "or, when given tmdb_id and media_type, return availability on Aryeh's subscribed "
        "platforms across all TMDb geos. Uses Doppler/environment secrets; Home Assistant "
        "is not used for search logic."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "query": {"type": "string", "description": "Movie/show title to search for."},
            "tmdb_id": {"type": "integer", "description": "Selected TMDb ID for provider lookup."},
            "media_type": {"type": "string", "enum": ["movie", "tv"], "description": "Selected media type."},
            "country_code": {"type": "string", "description": "Optional selected country/region code for RapidAPI deeplink lookup, e.g. US, IL, GB."},
            "provider_id": {"type": "integer", "description": "Optional selected TMDb provider ID for RapidAPI deeplink lookup."},
            "limit": {"type": "integer", "description": "Maximum chat-sized search results, default 5."},
        },
        "required": ["query"],
    },
}


from tools.registry import registry  # noqa: E402

registry.register(
    name="streaming_search",
    toolset="streaming",
    schema=STREAMING_SEARCH_SCHEMA,
    handler=lambda args, **kwargs: streaming_search_tool(
        query=args.get("query", ""),
        tmdb_id=args.get("tmdb_id"),
        media_type=args.get("media_type"),
        country_code=args.get("country_code"),
        provider_id=args.get("provider_id"),
        limit=args.get("limit", 5),
    ),
    check_fn=_check_streaming_available,
    emoji="🎬",
)
