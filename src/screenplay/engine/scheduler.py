"""Scheduler: dispatches timed playback events to a platform bridge."""

from __future__ import annotations

import asyncio

from screenplay.bridge.protocol import PlatformBridge
from screenplay.model.events import (
    AddReactionEvent,
    PlaybackEvent,
    SendMessageEvent,
    ShowTypingEvent,
)


class Scheduler:
    """Executes a sorted list of playback events with proper timing.

    The scheduler is purely mechanical: it sleeps between events and
    dispatches each to the bridge. It knows nothing about scripts, scenes,
    or improv — it only consumes flat PlaybackEvent lists.
    """

    def __init__(self, bridge: PlatformBridge) -> None:
        self.bridge = bridge
        # Maps beat labels to message IDs returned by send_message,
        # populated by the caller (scripted engine) for reaction resolution.
        self.message_ids: dict[str, str] = {}

    async def run(self, events: list[PlaybackEvent]) -> None:
        """Execute events in order, sleeping between them."""
        sorted_events = sorted(events, key=lambda e: e.fire_at)
        start_time = asyncio.get_event_loop().time()

        for event in sorted_events:
            # Sleep until this event's fire time
            now = asyncio.get_event_loop().time() - start_time
            delay = event.fire_at - now
            if delay > 0:
                await asyncio.sleep(delay)

            await self._dispatch(event)

    async def _dispatch(self, event: PlaybackEvent) -> None:
        if isinstance(event, ShowTypingEvent):
            await self.bridge.show_typing(event.character, event.channel, event.duration_s)
        elif isinstance(event, SendMessageEvent):
            msg_id = await self.bridge.send_message(event.character, event.channel, event.text)
            # Store message ID if this event has a label attached
            if hasattr(event, "_label") and event._label:
                self.message_ids[event._label] = msg_id
        elif isinstance(event, AddReactionEvent):
            target_id = event.target_message_id
            # Resolve label reference if the target is a label
            if target_id in self.message_ids:
                target_id = self.message_ids[target_id]
            await self.bridge.add_reaction(event.character, event.channel, target_id, event.emoji)
