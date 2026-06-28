import importlib.util
from pathlib import Path


def load_percy_plugin():
    path = Path.home() / ".hermes" / "plugins" / "percy" / "__init__.py"
    spec = importlib.util.spec_from_file_location("percy_plugin_under_test", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def make_provider(module):
    provider = module.PercyMemoryProvider()
    provider._active = True
    provider._auto_recall = True
    provider._recall_mode = "index"
    provider._require_index = True
    provider._prefetch_cache_seconds = 60
    provider._prefetch_timeout = 1
    provider._recall_limit = 5
    provider._pinned_limit = 3
    provider._recent_limit = 2
    provider._open_loop_limit = 1
    provider._artifact_limit = 1
    return provider


def test_percy_prefetch_uses_same_query_cache(monkeypatch):
    module = load_percy_plugin()
    provider = make_provider(module)
    calls = {"count": 0}

    def fake_call(command, args, *, timeout=None):
        calls["count"] += 1
        return {"success": True, "formatted": "cached memory", "counts": {}}

    monkeypatch.setattr(provider, "_call", fake_call)

    assert provider.prefetch("remember this", session_id="s1") == "cached memory"
    assert provider.prefetch("remember this", session_id="s1") == "cached memory"
    assert calls["count"] == 1


def test_percy_prefetch_degrades_to_recent_session_cache(monkeypatch):
    module = load_percy_plugin()
    provider = make_provider(module)

    monkeypatch.setattr(
        provider,
        "_call",
        lambda command, args, *, timeout=None: {"success": True, "formatted": "last good memory", "counts": {}},
    )
    assert provider.prefetch("first useful query", session_id="s1") == "last good memory"

    def fail_call(command, args, *, timeout=None):
        raise TimeoutError("simulated recall timeout")

    monkeypatch.setattr(provider, "_call", fail_call)
    assert provider.prefetch("different useful query", session_id="s1") == "last good memory"


def test_percy_prefetch_timeout_without_cache_returns_empty(monkeypatch):
    module = load_percy_plugin()
    provider = make_provider(module)

    def fail_call(command, args, *, timeout=None):
        raise TimeoutError("simulated recall timeout")

    monkeypatch.setattr(provider, "_call", fail_call)

    assert provider.prefetch("brand new slow query", session_id="s1") == ""


def test_recall_worker_timeout_does_not_spawn_cli_fallback(monkeypatch):
    module = load_percy_plugin()
    provider = make_provider(module)
    provider._recall_transport = "stdio"

    def slow_worker(command, args, *, timeout):
        raise TimeoutError("worker timeout")

    def unexpected_cli(command, args, *, timeout=None):
        raise AssertionError("CLI fallback should not run after worker timeout")

    monkeypatch.setattr(provider, "_call_recall_worker", slow_worker)
    monkeypatch.setattr(provider, "_call_cli", unexpected_cli)

    try:
        provider._call("recall_index", {"query": "slow"}, timeout=1)
    except TimeoutError:
        pass
    else:
        raise AssertionError("expected worker timeout")
