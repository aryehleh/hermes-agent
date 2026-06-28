import json

import pytest

from gateway.streaming_command import handle_stream_command, handle_stream_more, has_stream_more_state
from gateway.streaming_payload import build_streaming_search_payload
from gateway.watch_command import handle_watch_command
from hermes_cli.commands import resolve_command


class DummyEvent:
    def __init__(self, text):
        self.text = text

    def get_command_args(self):
        return self.text.split(" ", 1)[1] if " " in self.text else ""


@pytest.fixture(autouse=True)
def isolated_stream_state(monkeypatch, tmp_path):
    monkeypatch.setattr("gateway.streaming_command._STATE_PATH", tmp_path / "stream_state.json")
    monkeypatch.setattr("gateway.streaming_intents._INTENT_PATH", tmp_path / "streaming_intents.json")


def test_stream_command_is_registered_for_gateway():
    cmd = resolve_command("stream")

    assert cmd is not None
    assert cmd.name == "stream"
    assert cmd.gateway_only is True


def test_watch_command_is_registered_for_gateway():
    cmd = resolve_command("watch")

    assert cmd is not None
    assert cmd.name == "watch"
    assert cmd.gateway_only is True


@pytest.mark.asyncio
async def test_stream_command_requires_a_title():
    response = await handle_stream_command(DummyEvent("/stream"))

    assert "Usage: /stream <movie or show>" in response


@pytest.mark.asyncio
async def test_stream_command_resolves_title_and_returns_top_five(monkeypatch):
    calls = []

    def fake_streaming_search_tool(query, tmdb_id=None, media_type=None, limit=5, **kwargs):
        calls.append({"query": query, "tmdb_id": tmdb_id, "media_type": media_type, "limit": limit})
        if tmdb_id is None:
            return json.dumps({
                "results": [{
                    "tmdb_id": 1,
                    "media_type": "tv",
                    "title": "Mr Inbetween",
                    "year": "2018",
                }]
            })
        return json.dumps({
            "title": {"title": "Mr Inbetween", "year": "2018", "media_type": "tv"},
            "providers": {
                "US": [
                    {"provider_name": "Hulu", "availability": ["flatrate"]},
                    {"provider_name": "Prime Video", "availability": ["buy"]},
                ],
                "GB": [
                    {"provider_name": "Disney Plus", "availability": ["flatrate"]},
                    {"provider_name": "Apple TV", "availability": ["buy"]},
                ],
                "JP": [
                    {"provider_name": "Netflix", "availability": ["flatrate"]},
                ],
                "BR": [
                    {"provider_name": "Prime Video", "availability": ["buy"]},
                ],
            },
        })

    monkeypatch.setattr("gateway.streaming_command.streaming_search_tool", fake_streaming_search_tool)

    response = await handle_stream_command(DummyEvent("/stream mr inbetween"))

    assert calls == [
        {"query": "mr inbetween", "tmdb_id": None, "media_type": None, "limit": 5},
        {"query": "mr inbetween", "tmdb_id": 1, "media_type": "tv", "limit": 5},
    ]
    assert response.startswith("Mr Inbetween (TV, 2018)\n\nTop 5 options for your setup:")
    assert "1. Hulu — 🇺🇸 US" in response
    assert "2. Prime Video — 🇺🇸 US" in response
    assert "3. Apple TV — 🇬🇧 UK" in response
    assert "4. Disney Plus — 🇬🇧 UK" in response
    assert "5. Netflix — 🇯🇵 Japan" in response
    assert "included" not in response
    assert "flatrate" not in response
    assert "buy" not in response
    assert "Say “more” for the next five options" in response
    assert "Ranking: geos first" not in response
    assert "No Home Assistant involved" not in response


@pytest.mark.asyncio
async def test_stream_command_handles_normalized_provider_list_from_streaming_tool(monkeypatch):
    def fake_streaming_search_tool(query, tmdb_id=None, media_type=None, limit=5, **kwargs):
        if tmdb_id is None:
            return json.dumps({
                "results": [{
                    "tmdb_id": 1396,
                    "media_type": "tv",
                    "title": "Breaking Bad",
                    "year": "2008",
                }]
            })
        return json.dumps({
            "source": "tmdb_watch_providers",
            "tmdb_id": 1396,
            "media_type": "tv",
            "providers": [
                {
                    "name": "Netflix",
                    "countries": [
                        {"code": "US", "name": "United States", "types": ["flatrate"]},
                        {"code": "GB", "name": "United Kingdom", "types": ["flatrate"]},
                    ],
                },
                {
                    "name": "Apple TV",
                    "countries": [
                        {"code": "US", "name": "United States", "types": ["buy"]},
                    ],
                },
            ],
        })

    monkeypatch.setattr("gateway.streaming_command.streaming_search_tool", fake_streaming_search_tool)

    response = await handle_stream_command(DummyEvent("/stream breaking bad"))

    assert "Breaking Bad (TV, 2008)" in response
    assert "1. Netflix — 🇺🇸 US" in response
    assert "2. Apple TV — 🇺🇸 US" in response
    assert "3. Netflix — 🇬🇧 UK" in response
    assert "included" not in response
    assert "flatrate" not in response
    assert "buy" not in response
    assert "No matches found" not in response


@pytest.mark.asyncio
async def test_stream_more_returns_saved_next_page(monkeypatch, tmp_path):
    monkeypatch.setattr("gateway.streaming_command._STATE_PATH", tmp_path / "stream_state.json")

    def fake_streaming_search_tool(query, tmdb_id=None, media_type=None, limit=5, **kwargs):
        if tmdb_id is None:
            return json.dumps({
                "results": [{
                    "tmdb_id": 1396,
                    "media_type": "tv",
                    "title": "Breaking Bad",
                    "year": "2008",
                }]
            })
        return json.dumps({
            "title": {"title": "Breaking Bad", "year": "2008", "media_type": "tv"},
            "providers": [
                {
                    "name": "Netflix",
                    "countries": [
                        {"code": "IL", "types": ["flatrate"]},
                        {"code": "US", "types": ["flatrate"]},
                        {"code": "GB", "types": ["flatrate"]},
                        {"code": "NL", "types": ["flatrate"]},
                        {"code": "DE", "types": ["flatrate"]},
                        {"code": "FR", "types": ["flatrate"]},
                        {"code": "ES", "types": ["flatrate"]},
                    ],
                }
            ],
        })

    monkeypatch.setattr("gateway.streaming_command.streaming_search_tool", fake_streaming_search_tool)

    first = await handle_stream_command(DummyEvent("/stream breaking bad"), session_key="chat-1")
    assert "1. Netflix — 🇮🇱 Israel" in first
    assert "5. Netflix — 🇩🇪 Germany" in first
    assert "Say “more” for the next five options" in first
    assert has_stream_more_state("chat-1") is True

    second = await handle_stream_more(DummyEvent("More"), session_key="chat-1")
    assert second is not None
    assert second.startswith("Breaking Bad (TV, 2008)\n\nOptions 6-7 for your setup:")
    assert "6. Netflix — 🇳🇱 Netherlands" in second
    assert "7. Netflix — 🇪🇸 Spain" in second
    assert "No more options after this." in second


def test_stream_more_state_is_scoped_by_session(monkeypatch, tmp_path):
    monkeypatch.setattr("gateway.streaming_command._STATE_PATH", tmp_path / "stream_state.json")

    assert has_stream_more_state("other-chat") is False


def test_build_streaming_search_payload_is_sanitized_and_pageable():
    def fake_streaming_search_tool(query, tmdb_id=None, media_type=None, limit=5, **kwargs):
        if tmdb_id is None:
            return json.dumps({
                "success": True,
                "results": [{"tmdb_id": 42, "media_type": "movie", "title": "The Matrix", "year": "1999"}],
            })
        return json.dumps({
            "success": True,
            "title": {"title": "The Matrix", "year": "1999", "media_type": "movie"},
            "raw_secret_like_field": "must_not_be_returned",
            "providers": [
                {"name": "Netflix", "provider_ids": [8], "countries": [{"code": "US", "types": ["flatrate"]}]},
                {"name": "Totally Unsupported", "countries": [{"code": "US", "types": ["flatrate"]}]},
                {"name": "Prime Video", "provider_ids": [9], "countries": [{"code": "GB", "types": ["buy"]}]},
            ],
        })

    payload = build_streaming_search_payload("matrix", start=1, limit=1, search_fn=fake_streaming_search_tool)

    assert payload["ok"] is True
    assert payload["selected_title"] == {
        "tmdb_id": 42,
        "media_type": "movie",
        "name": "The Matrix",
        "title": "The Matrix",
        "year": "1999",
        "poster_url": "",
    }
    assert payload["page"] == {"start": 1, "limit": 1, "returned": 1, "total_known": 2, "has_more": False, "next_start": None}
    assert payload["options"][0]["provider"] == "Prime Video"
    assert payload["options"][0]["country_code"] == "GB"
    serialized = json.dumps(payload)
    assert "must_not_be_returned" not in serialized
    assert "Totally Unsupported" not in serialized
    assert payload["intent_id"].startswith("strm_")
    assert payload["options"][0]["option_id"].startswith("opt_")


@pytest.mark.asyncio
async def test_watch_command_dry_run_selects_number_from_last_stream(monkeypatch):
    def fake_streaming_search_tool(query, tmdb_id=None, media_type=None, limit=5, **kwargs):
        if tmdb_id is None:
            return json.dumps({
                "results": [{"tmdb_id": 1396, "media_type": "tv", "title": "Breaking Bad", "year": "2008"}]
            })
        return json.dumps({
            "title": {"title": "Breaking Bad", "year": "2008", "media_type": "tv"},
            "providers": [
                {"name": "Netflix", "countries": [{"code": "US", "types": ["flatrate"]}]},
            ],
        })

    monkeypatch.setattr("gateway.streaming_command.streaming_search_tool", fake_streaming_search_tool)

    await handle_stream_command(DummyEvent("/stream breaking bad"), session_key="chat-1")
    response = await handle_watch_command(DummyEvent("/watch 1"), session_key="chat-1")

    assert "Selected: Breaking Bad" in response
    assert "Option: Netflix — 🇺🇸 United States" in response
    assert "Dry run only for now" in response
    assert "Would switch VPN to United States ⛔ not implemented yet" in response
    assert "Would launch Netflix via media_player.select_source" in response


@pytest.mark.asyncio
async def test_watch_status_reports_blocked_live_execution():
    response = await handle_watch_command(DummyEvent("/watch status"))

    assert "Watch readiness:" in response
    assert "✅ search" in response
    assert "⛔ vpn" in response
    assert "Live execution is not enabled yet" in response
