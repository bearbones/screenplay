"""Shared test helpers."""

from __future__ import annotations

import uuid

from screenplay.bridge.protocol import PlatformBridge
from screenplay.model.events import ChannelRef


class RecordingBridge(PlatformBridge):
    """A bridge that records all calls for assertion in tests."""

    def __init__(self) -> None:
        self.calls: list[tuple] = []

    async def send_message(self, character: str, channel: ChannelRef, text: str) -> str:
        msg_id = uuid.uuid4().hex[:8]
        self.calls.append(("send_message", character, channel.channel_id, text))
        return msg_id

    async def show_typing(self, character: str, channel: ChannelRef, duration_s: float) -> None:
        self.calls.append(("show_typing", character, channel.channel_id, duration_s))

    async def add_reaction(
        self, character: str, channel: ChannelRef, message_id: str, emoji: str
    ) -> None:
        self.calls.append(("add_reaction", character, channel.channel_id, message_id, emoji))

    async def ensure_character(self, character: str, display_name: str, avatar_url: str | None = None) -> None:
        self.calls.append(("ensure_character", character, display_name))

    async def resolve_channel(self, name: str) -> ChannelRef:
        return ChannelRef(channel_id=name)
