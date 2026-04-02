"""Tests for the scripted engine (beat -> event resolution)."""

from datetime import timedelta

import pytest

from screenplay.engine.scripted import resolve_scene
from screenplay.model.events import AddReactionEvent, SendMessageEvent, ShowTypingEvent
from screenplay.model.script import Beat, Scene, Timing
from tests.helpers import RecordingBridge


@pytest.fixture
def bridge():
    return RecordingBridge()


@pytest.mark.asyncio
async def test_absolute_timing(bridge):
    scene = Scene(
        name="test",
        channel="#ch",
        beats=[
            Beat(character="a", timing=Timing(timedelta(seconds=0)), text="first"),
            Beat(character="b", timing=Timing(timedelta(seconds=5)), text="second"),
        ],
    )
    events = await resolve_scene(scene, bridge)
    assert len(events) == 2
    assert events[0].fire_at == 0.0
    assert events[1].fire_at == 5.0


@pytest.mark.asyncio
async def test_relative_timing(bridge):
    scene = Scene(
        name="test",
        channel="#ch",
        beats=[
            Beat(character="a", timing=Timing(timedelta(seconds=0)), text="first"),
            Beat(character="b", timing=Timing(timedelta(seconds=3), relative=True), text="second"),
        ],
    )
    events = await resolve_scene(scene, bridge)
    assert events[0].fire_at == 0.0
    assert events[1].fire_at == 3.0  # 0 + 3


@pytest.mark.asyncio
async def test_typing_before_message(bridge):
    scene = Scene(
        name="test",
        channel="#ch",
        beats=[
            Beat(
                character="a",
                timing=Timing(timedelta(seconds=0)),
                text="hello",
                typing=2.0,
            ),
        ],
    )
    events = await resolve_scene(scene, bridge)
    assert len(events) == 2
    typing_evt = events[0]
    msg_evt = events[1]
    assert isinstance(typing_evt, ShowTypingEvent)
    assert typing_evt.fire_at == 0.0
    assert typing_evt.duration_s == 2.0
    assert isinstance(msg_evt, SendMessageEvent)
    assert msg_evt.fire_at == 2.0  # after typing


@pytest.mark.asyncio
async def test_relative_timing_after_typing_message(bridge):
    """Relative timing should be based on when the message fires, not the typing start."""
    scene = Scene(
        name="test",
        channel="#ch",
        beats=[
            Beat(character="a", timing=Timing(timedelta(seconds=0)), text="first", typing=2.0),
            Beat(character="b", timing=Timing(timedelta(seconds=1), relative=True), text="reply"),
        ],
    )
    events = await resolve_scene(scene, bridge)
    # typing at 0, message at 2, reply at 3
    msg_events = [e for e in events if isinstance(e, SendMessageEvent)]
    assert msg_events[0].fire_at == 2.0
    assert msg_events[1].fire_at == 3.0


@pytest.mark.asyncio
async def test_reaction_beat(bridge):
    scene = Scene(
        name="test",
        channel="#ch",
        beats=[
            Beat(character="a", timing=Timing(timedelta(seconds=0)), text="hi", label="msg1"),
            Beat(
                character="b",
                timing=Timing(timedelta(seconds=1), relative=True),
                reaction="heart",
                target="msg1",
            ),
        ],
    )
    events = await resolve_scene(scene, bridge)
    assert len(events) == 2
    assert isinstance(events[0], SendMessageEvent)
    assert isinstance(events[1], AddReactionEvent)
    assert events[1].emoji == "heart"
    assert events[1].target_message_id == "msg1"


@pytest.mark.asyncio
async def test_beat_channel_override(bridge):
    scene = Scene(
        name="test",
        channel="#default",
        beats=[
            Beat(character="a", timing=Timing(timedelta(0)), text="default channel"),
            Beat(character="a", timing=Timing(timedelta(seconds=1)), text="other", channel="#other"),
        ],
    )
    events = await resolve_scene(scene, bridge)
    assert events[0].channel.channel_id == "#default"
    assert events[1].channel.channel_id == "#other"


@pytest.mark.asyncio
async def test_no_channel_raises(bridge):
    scene = Scene(
        name="test",
        channel=None,  # no default
        beats=[
            Beat(character="a", timing=Timing(timedelta(0)), text="oops"),
        ],
    )
    with pytest.raises(ValueError, match="no channel"):
        await resolve_scene(scene, bridge)
