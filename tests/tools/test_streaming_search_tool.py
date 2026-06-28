"""Tests for the Hermes-first streaming search tool.

These tests use fixture data only. They must not call TMDb, RapidAPI, Doppler,
Home Assistant, or any external service.
"""

import json

import tools.streaming_search_tool as streaming_module
from tools.streaming_search_tool import (
    SUBSCRIBED_PROVIDER_ALIASES,
    StreamingSearchClient,
    build_chat_summary,
    country_sort_key,
    normalize_watch_providers,
    resolve_secret,
    streaming_search_tool,
)


TMDB_SEARCH_FIXTURE = {
    "results": [
        {
            "id": 1,
            "media_type": "movie",
            "title": "Warrior",
            "release_date": "2011-09-09",
            "overview": "Two brothers enter an MMA tournament.",
            "poster_path": "/warrior.jpg",
            "vote_average": 7.8,
        },
        {
            "id": 2,
            "media_type": "tv",
            "name": "Warrior",
            "first_air_date": "2019-04-05",
            "overview": "A martial arts crime drama.",
            "poster_path": "/warrior-tv.jpg",
            "vote_average": 8.0,
        },
        {"id": 3, "media_type": "person", "name": "Not a title"},
    ]
}


TMDB_PROVIDERS_FIXTURE = {
    "results": {
        "US": {
            "flatrate": [
                {"provider_id": 8, "provider_name": "Netflix", "logo_path": "/netflix.png"},
                {"provider_id": 999, "provider_name": "Random Platform", "logo_path": "/random.png"},
            ],
            "rent": [{"provider_id": 2, "provider_name": "Apple TV", "logo_path": "/apple.png"}],
        },
        "IL": {
            "flatrate": [{"provider_id": 119, "provider_name": "Amazon Prime Video", "logo_path": "/prime.png"}],
        },
        "GB": {
            "free": [{"provider_id": 38, "provider_name": "BBC iPlayer", "logo_path": "/bbc.png"}],
            "buy": [{"provider_id": 2, "provider_name": "Apple TV", "logo_path": "/apple.png"}],
        },
        "CA": {
            "flatrate": [{"provider_id": 1899, "provider_name": "Max", "logo_path": "/max.png"}],
        },
    }
}


class FixtureClient(StreamingSearchClient):
    def __init__(self):
        super().__init__(tmdb_token="fixture-token", rapidapi_key="fixture-rapid")
        self.calls = []

    def _tmdb_get(self, path, params=None):
        self.calls.append((path, params or {}))
        if path == "/search/multi":
            return TMDB_SEARCH_FIXTURE
        if path == "/movie/1/watch/providers":
            return TMDB_PROVIDERS_FIXTURE
        raise AssertionError(f"unexpected path: {path}")

    def _rapid_get(self, path):
        self.calls.append(("rapid", path))
        if path == "/shows/movie/1":
            return {
                "streamingOptions": {
                    "us": {
                        "netflix": [
                            {"link": "https://www.netflix.com/watch/example", "type": "subscription"}
                        ]
                    }
                }
            }
        raise AssertionError(f"unexpected rapid path: {path}")


def test_country_sort_key_prioritizes_israel_us_uk_then_other_english():
    countries = ["DE", "AU", "IL", "GB", "US", "CA", "JP"]
    assert sorted(countries, key=country_sort_key) == ["IL", "US", "GB", "CA", "AU", "DE", "JP"]


def test_normalize_watch_providers_filters_to_subscribed_platforms_and_keeps_all_countries():
    providers = normalize_watch_providers(TMDB_PROVIDERS_FIXTURE["results"])

    names = [p["name"] for p in providers]
    assert names == ["Netflix", "Max", "Prime Video", "BBC iPlayer", "Apple TV"]
    assert "Random Platform" not in names

    prime = next(p for p in providers if p["name"] == "Prime Video")
    assert prime["countries"] == [{"code": "IL", "name": "Israel", "types": ["flatrate"]}]

    apple = next(p for p in providers if p["name"] == "Apple TV")
    assert apple["countries"] == [
        {"code": "US", "name": "United States", "types": ["rent"]},
        {"code": "GB", "name": "United Kingdom", "types": ["buy"]},
    ]


def test_client_search_limits_to_five_chat_sized_results_and_excludes_people():
    client = FixtureClient()
    result = client.search("warrior", limit=5)

    assert len(result["results"]) == 2
    assert result["results"][0]["title"] == "Warrior"
    assert result["results"][0]["year"] == "2011"
    assert result["results"][1]["media_type"] == "tv"
    assert result["source"] == "tmdb"


def test_client_providers_returns_subscribed_platforms_with_sorted_geos():
    client = FixtureClient()
    result = client.providers(tmdb_id=1, media_type="movie")

    assert result["tmdb_id"] == 1
    assert result["media_type"] == "movie"
    assert result["source"] == "tmdb_watch_providers"
    assert [p["name"] for p in result["providers"]][:3] == ["Netflix", "Max", "Prime Video"]


def test_client_deeplink_uses_rapidapi_streaming_availability_shape():
    client = FixtureClient()
    result = client.deeplink(tmdb_id=1, media_type="movie", country_code="US", provider_id=8)

    assert result == {
        "source": "rapidapi_streaming_availability",
        "tmdb_id": 1,
        "media_type": "movie",
        "country_code": "US",
        "provider_id": 8,
        "link": "https://www.netflix.com/watch/example",
        "availability_type": "subscription",
    }


def test_chat_summary_limits_results_to_five_and_mentions_whatsapp_followup_shape():
    search_payload = {
        "query": "warrior",
        "results": [
            {"tmdb_id": i, "media_type": "movie", "title": f"Title {i}", "year": "2020", "overview": "Short."}
            for i in range(1, 8)
        ],
    }
    summary = build_chat_summary(search_payload, max_results=5)

    assert "Found 5 matches" in summary
    assert "1. Title 1 (2020) — movie" in summary
    assert "5. Title 5 (2020) — movie" in summary
    assert "Title 6" not in summary
    assert "Reply with a number" in summary


def test_subscribed_provider_aliases_include_user_platforms():
    aliases = " ".join(SUBSCRIBED_PROVIDER_ALIASES.values()).lower()
    for expected in ["netflix", "prime video", "hulu", "apple tv", "bbc iplayer", "cellcom tv", "disney+", "max"]:
        assert expected in aliases


def test_tool_handler_can_request_deeplink(monkeypatch):
    monkeypatch.setattr("tools.streaming_search_tool.StreamingSearchClient", FixtureClient)

    payload = json.loads(
        streaming_search_tool("Heat", tmdb_id=1, media_type="movie", country_code="US", provider_id=8)
    )

    assert payload["success"] is True
    assert payload["source"] == "rapidapi_streaming_availability"
    assert payload["link"] == "https://www.netflix.com/watch/example"
    assert "summary" in payload


def test_resolve_secret_caches_doppler_lookup_for_speed(monkeypatch):
    streaming_module._SECRET_CACHE.clear()
    calls = []

    class Proc:
        returncode = 0
        stdout = "cached-secret\n"

    def fake_run(*args, **kwargs):
        calls.append(args)
        return Proc()

    monkeypatch.delenv("TMDB_API_KEY", raising=False)
    monkeypatch.setattr(streaming_module.subprocess, "run", fake_run)

    assert resolve_secret(["TMDB_API_KEY"]) == "cached-secret"
    assert resolve_secret(["TMDB_API_KEY"]) == "cached-secret"
    assert len(calls) == 1


def test_search_results_are_cached_for_repeated_chat_requests():
    streaming_module._LOOKUP_CACHE.clear()
    client = FixtureClient()

    first = client.search("warrior", limit=5)
    second = client.search("warrior", limit=5)

    assert first == second
    assert [call[0] for call in client.calls].count("/search/multi") == 1
