"""Tests for the scheduler."""

import pytest

from screenplay.engine.scheduler import Scheduler
from screenplay.model.events import (
    AddReactionEvent,
    ChannelRef,
    SendMessageEvent,
    ShowTypingEvent,
)
from tests.helpers import RecordingBridge


@pytest.fixture
def bridge():
    return RecordingBridge()


@pytest.fixture
def channel():
    return ChannelRef(channel_id="#test")


@pytest.mark.asyncio
async def test_events_fire_in_order(bridge, channel):
    events = [
        SendMessageEvent(fire_at=0.1, character="bob", channel=channel, text="second"),
        SendMessageEvent(fire_at=0.0, character="alice", channel=channel, text="first"),
        SendMessageEvent(fire_at=0.2, character="alice", channel=channel, text="third"),
    ]
    scheduler = Scheduler(bridge)
    await scheduler.run(events)

    assert len(bridge.calls) == 3
    assert bridge.calls[0] == ("send_message", "alice", "#test", "first")
    assert bridge.calls[1] == ("send_message", "bob", "#test", "second")
    assert bridge.calls[2] == ("send_message", "alice", "#test", "third")


@pytest.mark.asyncio
async def test_typing_event(bridge, channel):
    events = [
        ShowTypingEvent(fire_at=0.0, character="alice", channel=channel, duration_s=0.5),
    ]
    scheduler = Scheduler(bridge)
    await scheduler.run(events)

    assert len(bridge.calls) == 1
    assert bridge.calls[0] == ("show_typing", "alice", "#test", 0.5)


@pytest.mark.asyncio
async def test_reaction_with_label(bridge, channel):
    msg_event = SendMessageEvent(fire_at=0.0, character="alice", channel=channel, text="hi")
    msg_event._label = "greeting"  # type: ignore[attr-defined]

    react_event = AddReactionEvent(
        fire_at=0.05,
        character="bob",
        channel=channel,
        target_message_id="greeting",
        emoji="wave",
    )
    scheduler = Scheduler(bridge)
    await scheduler.run([msg_event, react_event])

    assert len(bridge.calls) == 2
    assert bridge.calls[0] == ("send_message", "alice", "#test", "hi")
    # The reaction should resolve the label to the message ID
    assert bridge.calls[1][0] == "add_reaction"
    assert bridge.calls[1][1] == "bob"
    assert bridge.calls[1][4] == "wave"


@pytest.mark.asyncio
async def test_empty_events(bridge):
    scheduler = Scheduler(bridge)
    await scheduler.run([])
    assert len(bridge.calls) == 0
