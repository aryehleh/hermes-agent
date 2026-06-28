"""Registration tests for the streaming toolset."""

from toolsets import TOOLSETS, _HERMES_CORE_TOOLS


def test_streaming_toolset_exists_for_whatsapp_chat_lookups():
    assert "streaming" in TOOLSETS
    assert "streaming_search" in TOOLSETS["streaming"]["tools"]


def test_streaming_search_is_in_core_tools_for_gateway_sessions():
    assert "streaming_search" in _HERMES_CORE_TOOLS
