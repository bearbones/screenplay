"""Console bridge: prints playback actions to stdout for development/testing."""

from __future__ import annotations

import asyncio
import uuid

from screenplay.bridge.protocol import PlatformBridge
from screenplay.model.events import ChannelRef


class ConsoleBridge(PlatformBridge):
    """A bridge that prints actions to the console instead of a real platform."""

    def __init__(self) -> None:
        self._scene_start: float | None = None

    def _elapsed(self) -> str:
        if self._scene_start is None:
            self._scene_start = asyncio.get_event_loop().time()
        elapsed = asyncio.get_event_loop().time() - self._scene_start
        minutes, seconds = divmod(elapsed, 60)
        return f"{int(minutes):02d}:{seconds:05.2f}"

    async def send_message(self, character: str, channel: ChannelRef, text: str) -> str:
        msg_id = uuid.uuid4().hex[:8]
        ts = self._elapsed()
        chan = _fmt_channel(channel)
        print(f"[{ts}] {chan} | {character}: {text}")
        return msg_id

    async def show_typing(self, character: str, channel: ChannelRef, duration_s: float) -> None:
        ts = self._elapsed()
        chan = _fmt_channel(channel)
        print(f"[{ts}] {chan} | {character} is typing... ({duration_s:.1f}s)")
        await asyncio.sleep(duration_s)

    async def add_reaction(
        self, character: str, channel: ChannelRef, message_id: str, emoji: str
    ) -> None:
        ts = self._elapsed()
        chan = _fmt_channel(channel)
        print(f"[{ts}] {chan} | {character} reacted :{emoji}: to {message_id}")

    async def ensure_character(self, character: str, display_name: str, avatar_url: str | None = None) -> None:
        print(f"[setup] Character ready: {character} ({display_name})")

    async def resolve_channel(self, name: str) -> ChannelRef:
        return ChannelRef(channel_id=name)


def _fmt_channel(ref: ChannelRef) -> str:
    if ref.thread_id:
        return f"{ref.channel_id}/{ref.thread_id}"
    return ref.channel_id
