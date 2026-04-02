"""Scripted engine: resolves scene beats into flat playback events."""

from __future__ import annotations

from screenplay.bridge.protocol import PlatformBridge
from screenplay.model.events import (
    AddReactionEvent,
    ChannelRef,
    PlaybackEvent,
    SendMessageEvent,
    ShowTypingEvent,
)
from screenplay.model.script import Beat, Scene


async def resolve_scene(scene: Scene, bridge: PlatformBridge) -> list[PlaybackEvent]:
    """Convert a scripted scene's beats into a sorted list of playback events.

    Resolves relative timing to absolute, pairs typing indicators with messages,
    and resolves channel names through the bridge.
    """
    events: list[PlaybackEvent] = []
    current_time = 0.0  # tracks absolute time for relative beat resolution

    for beat in scene.beats:
        # Resolve timing
        offset_s = beat.timing.offset.total_seconds()
        if beat.timing.relative:
            fire_at = current_time + offset_s
        else:
            fire_at = offset_s

        # Resolve channel (beat-level overrides scene default)
        channel_name = beat.channel or scene.channel
        if channel_name is None:
            raise ValueError(
                f"Beat for {beat.character!r} has no channel and scene "
                f"{scene.name!r} has no default channel"
            )
        channel_ref = await bridge.resolve_channel(channel_name)
        if beat.thread:
            channel_ref = ChannelRef(channel_id=channel_ref.channel_id, thread_id=beat.thread)

        if beat.text is not None:
            # Optional typing indicator before the message
            if beat.typing is not None:
                events.append(ShowTypingEvent(
                    fire_at=fire_at,
                    character=beat.character,
                    channel=channel_ref,
                    duration_s=beat.typing,
                ))
                message_time = fire_at + beat.typing
            else:
                message_time = fire_at

            msg_event = SendMessageEvent(
                fire_at=message_time,
                character=beat.character,
                channel=channel_ref,
                text=beat.text,
            )
            # Attach label for reaction cross-referencing
            if beat.label:
                msg_event._label = beat.label  # type: ignore[attr-defined]
            events.append(msg_event)
            current_time = message_time

        elif beat.reaction is not None:
            # Reaction — target is a label reference resolved at dispatch time
            events.append(AddReactionEvent(
                fire_at=fire_at,
                character=beat.character,
                channel=channel_ref,
                target_message_id=beat.target or "",
                emoji=beat.reaction,
            ))
            current_time = fire_at

        elif beat.typing_duration is not None:
            # Standalone typing indicator (no message follows)
            events.append(ShowTypingEvent(
                fire_at=fire_at,
                character=beat.character,
                channel=channel_ref,
                duration_s=beat.typing_duration,
            ))
            current_time = fire_at + beat.typing_duration

        else:
            raise ValueError(f"Beat for {beat.character!r} has no action (text, reaction, or typing_duration)")

    return sorted(events, key=lambda e: e.fire_at)
