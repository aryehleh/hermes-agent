from __future__ import annotations

from typing import Any, Dict, Optional

import pytest

from gateway.config import Platform, PlatformConfig
from gateway.platforms.base import BasePlatformAdapter, SendResult


class EditableAdapter(BasePlatformAdapter):
    def __init__(self):
        super().__init__(PlatformConfig(enabled=True), Platform.LOCAL)
        self.sent: list[tuple[str, str, Optional[Dict[str, Any]]]] = []
        self.edited: list[tuple[str, str, str]] = []

    async def connect(self) -> bool:
        return True

    async def disconnect(self) -> None:
        return None

    async def send(
        self,
        chat_id: str,
        content: str,
        reply_to: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> SendResult:
        self.sent.append((chat_id, content, metadata))
        return SendResult(success=True, message_id=f"msg-{len(self.sent)}")

    async def edit_message(
        self,
        chat_id: str,
        message_id: str,
        content: str,
        *,
        finalize: bool = False,
    ) -> SendResult:
        self.edited.append((chat_id, message_id, content))
        return SendResult(success=True, message_id=message_id)

    async def get_chat_info(self, chat_id: str) -> Dict[str, Any]:
        return {"name": chat_id, "type": "dm"}


class NonEditableAdapter(BasePlatformAdapter):
    def __init__(self):
        super().__init__(PlatformConfig(enabled=True), Platform.LOCAL)
        self.sent: list[tuple[str, str, Optional[Dict[str, Any]]]] = []
        self.edited: list[tuple[str, str, str]] = []

    async def connect(self) -> bool:
        return True

    async def disconnect(self) -> None:
        return None

    async def send(
        self,
        chat_id: str,
        content: str,
        reply_to: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> SendResult:
        self.sent.append((chat_id, content, metadata))
        return SendResult(success=True, message_id=f"msg-{len(self.sent)}")

    async def get_chat_info(self, chat_id: str) -> Dict[str, Any]:
        return {"name": chat_id, "type": "dm"}


@pytest.mark.asyncio
async def test_base_status_updates_edit_in_place_for_editable_adapters():
    adapter = EditableAdapter()

    first = await adapter.send_or_update_status("chat-1", "run-1", "starting")
    second = await adapter.send_or_update_status("chat-1", "run-1", "still working")

    assert first.message_id == "msg-1"
    assert second.message_id == "msg-1"
    assert adapter.sent == [("chat-1", "starting", None)]
    assert adapter.edited == [("chat-1", "msg-1", "still working")]


@pytest.mark.asyncio
async def test_base_status_updates_send_only_once_without_edit_support():
    adapter = NonEditableAdapter()

    first = await adapter.send_or_update_status("chat-1", "run-1", "starting")
    second = await adapter.send_or_update_status("chat-1", "run-1", "still working")

    assert first.message_id == "msg-1"
    assert second.message_id == "msg-1"
    assert adapter.sent == [("chat-1", "starting", None)]
    assert adapter.edited == []


@pytest.mark.asyncio
async def test_base_status_updates_keep_status_keys_independent():
    adapter = EditableAdapter()

    await adapter.send_or_update_status("chat-1", "run-1", "starting")
    await adapter.send_or_update_status("chat-1", "run-2", "starting")

    assert adapter.sent == [
        ("chat-1", "starting", None),
        ("chat-1", "starting", None),
    ]
    assert adapter.edited == []
