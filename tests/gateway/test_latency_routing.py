from gateway.run import (
    _classify_gateway_turn,
    _gateway_route_extra_toolsets,
    _gateway_turn_policy,
    _merge_gateway_toolsets,
)


def test_classify_simple_question_avoids_tools():
    assert _classify_gateway_turn("hey") == "simple_answer"
    assert _classify_gateway_turn("ELI5 what the latency fixes are") == "simple_answer"
    assert _classify_gateway_turn("Does memory run on every message?") == "simple_answer"


def test_classify_memory_and_tool_turns():
    assert _classify_gateway_turn("Do you remember what I said last time?") == "memory_needed"
    assert _classify_gateway_turn("Check the gateway logs and tell me what happened") == "tool_needed"
    assert _classify_gateway_turn("Implement the remaining Hermes latency plan end to end") == "deep_work"


def test_classify_project_context_questions_do_not_fast_path():
    cases = [
        "Explain to me the remaining issues with the home assistant implementation",
        "what's left with the dashboard",
        "why can't it solve the HA issue",
        "explain the Percy memory implementation",
        "what are the remaining Hermes issues",
    ]
    for message in cases:
        assert _classify_gateway_turn(message) == "context_answer"


def test_simple_policy_disables_memory_and_tools(monkeypatch):
    monkeypatch.delenv("HERMES_GATEWAY_TURN_ROUTING", raising=False)
    policy = _gateway_turn_policy("simple_answer", 90)
    assert policy["max_iterations"] == 1
    assert policy["skip_memory"] is True
    assert policy["enabled_toolsets"] == []


def test_context_policy_keeps_memory_and_platform_tools(monkeypatch):
    monkeypatch.delenv("HERMES_GATEWAY_TURN_ROUTING", raising=False)
    policy = _gateway_turn_policy("context_answer", 90)
    assert policy["max_iterations"] == 6
    assert policy["skip_memory"] is False
    assert policy["enabled_toolsets"] is None

    extras = list(policy.get("extra_toolsets") or [])
    extras.extend(_gateway_route_extra_toolsets(policy["route"], "remaining Home Assistant dashboard issues"))
    merged = _merge_gateway_toolsets(["terminal", "homeassistant", "percy-memory"], extras)
    assert "memory" in merged
    assert "homeassistant" in merged
    assert "terminal" in merged


def test_routing_can_be_disabled(monkeypatch):
    monkeypatch.setenv("HERMES_GATEWAY_TURN_ROUTING", "false")
    policy = _gateway_turn_policy("simple_answer", 90)
    assert policy["route"] == "deep_work"
    assert policy["max_iterations"] == 90
    assert policy["skip_memory"] is False
