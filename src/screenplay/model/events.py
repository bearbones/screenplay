"""Flat, resolved playback events consumed by the scheduler."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class ChannelRef:
    """Opaque reference to a channel or thread on any platform."""

    channel_id: str
    thread_id: str | None = None


@dataclass
class PlaybackEvent:
    """Base for all timed playback events."""

    fire_at: float  # seconds from scene start
    character: str
    channel: ChannelRef


@dataclass
class SendMessageEvent(PlaybackEvent):
    text: str = ""


@dataclass
class ShowTypingEvent(PlaybackEvent):
    duration_s: float = 0.0


@dataclass
class AddReactionEvent(PlaybackEvent):
    target_message_id: str = ""
    emoji: str = ""
