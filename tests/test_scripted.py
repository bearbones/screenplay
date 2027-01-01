"""Tests for the scripted engine (beat -> event resolution)."""

import math
import random
from datetime import timedelta
from unittest.mock import patch

import pytest
from click.testing import CliRunner

from screenplay.cli import main
from screenplay.engine.scripted import resolve_scene
from screenplay.model.events import AddReactionEvent, ChannelRef, SendMessageEvent, ShowTypingEvent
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


@pytest.mark.asyncio
async def test_seeded_random_scenes_resolve_exact_events(bridge):
    rng = random.Random(20270102)
    for trial in range(100):
        beats: list[Beat] = []
        expected: list[tuple] = []
        current_time = 0.0
        for i in range(rng.randint(0, 15)):
            relative = rng.choice([True, False])
            offset_s = round(rng.uniform(0, 10), 2)
            offset = timedelta(seconds=offset_s)
            fire_at = (current_time + offset_s) if relative else offset_s
            char = rng.choice(["alice", "bob", "carol"])
            ch_override = rng.choice([None, "#side"])
            thread = rng.choice([None, "t1"])
            eff_ch = ch_override or "#main"
            kind = rng.choice(["text", "react", "typing_duration"])

            if kind == "text":
                typing = round(rng.uniform(0, 3), 2) if rng.random() < 0.5 else None
                label = f"lbl_{i}" if rng.random() < 0.4 else None
                beats.append(
                    Beat(
                        character=char,
                        timing=Timing(offset, relative=relative),
                        channel=ch_override,
                        thread=thread,
                        text=f"m{i}",
                        typing=typing,
                        label=label,
                    )
                )
                if typing is not None:
                    expected.append(("typing", fire_at, i, char, eff_ch, thread, typing))
                    msg_time = fire_at + typing
                else:
                    msg_time = fire_at
                expected.append(("msg", msg_time, i, char, eff_ch, thread, f"m{i}", label))
                current_time = msg_time
            elif kind == "react":
                target = f"lbl_{rng.randint(0, i)}"
                beats.append(
                    Beat(
                        character=char,
                        timing=Timing(offset, relative=relative),
                        channel=ch_override,
                        thread=thread,
                        reaction="heart",
                        target=target,
                    )
                )
                expected.append(("react", fire_at, i, char, eff_ch, thread, target, "heart"))
                current_time = fire_at
            else:
                dur = round(rng.uniform(0, 3), 2)
                beats.append(
                    Beat(
                        character=char,
                        timing=Timing(offset, relative=relative),
                        channel=ch_override,
                        thread=thread,
                        typing_duration=dur,
                    )
                )
                expected.append(("typing", fire_at, i, char, eff_ch, thread, dur))
                current_time = fire_at + dur

        scene = Scene(name=f"s{trial}", channel="#main", beats=beats)
        events = await resolve_scene(scene, bridge)

        expected_sorted = sorted(expected, key=lambda item: item[1])
        assert len(events) == len(expected_sorted)
        for prev, curr in zip(events, events[1:]):
            assert prev.fire_at <= curr.fire_at

        for evt, exp in zip(events, expected_sorted):
            assert math.isfinite(evt.fire_at) and evt.fire_at >= 0.0
            assert evt.fire_at == pytest.approx(exp[1])
            assert evt.character == exp[3]
            assert evt.channel.channel_id == exp[4]
            assert evt.channel.thread_id == exp[5]
            if exp[0] == "typing":
                assert isinstance(evt, ShowTypingEvent)
                assert evt.duration_s == pytest.approx(exp[6])
            elif exp[0] == "msg":
                assert isinstance(evt, SendMessageEvent)
                assert evt.text == exp[6]
                assert getattr(evt, "_label", None) == exp[7]
            else:
                assert isinstance(evt, AddReactionEvent)
                assert evt.target_message_id == exp[6]
                assert evt.emoji == exp[7]


@pytest.mark.asyncio
async def test_thread_uses_resolved_channel_id(bridge):
    scene = Scene(
        name="test",
        channel="#chat",
        beats=[Beat(character="a", timing=Timing(timedelta(0)), thread="t1", text="hi")],
    )
    with patch.object(bridge, "resolve_channel", return_value=ChannelRef("room42")) as resolve:
        events = await resolve_scene(scene, bridge)

    resolve.assert_awaited_once_with("#chat")
    assert events[0].channel == ChannelRef(channel_id="room42", thread_id="t1")


@pytest.fixture
def play_script(tmp_path):
    script = tmp_path / "story.yaml"
    script.write_text(
        """\
characters:
  alice: {display_name: Alice}
scenes:
  - name: morning
    channel: "#chat"
    beats: [{character: alice, text: hello}]
  - name: interlude
    mode: improv
  - name: morning_after
    channel: "#chat"
    beats: [{character: alice, text: goodbye}]
"""
    )
    return script


def test_play_defaults_to_scripted_scenes_in_order(play_script):
    result = CliRunner().invoke(main, ["play", str(play_script)])

    assert result.exit_code == 0, result.output
    assert "interlude" not in result.output
    setup = result.output.index("alice (Alice)")
    first = result.output.index("#chat | alice: hello")
    second = result.output.index("#chat | alice: goodbye")
    assert setup < first < second


def test_play_selects_only_the_named_scene(play_script):
    result = CliRunner().invoke(main, ["play", str(play_script), "--scene", "morning"])

    assert result.exit_code == 0, result.output
    assert "alice: hello" in result.output
    assert "alice: goodbye" not in result.output


def test_play_missing_scene_exits_with_error(play_script):
    result = CliRunner().invoke(main, ["play", str(play_script), "-s", "missing"])

    assert result.exit_code == 1
    assert "Scene 'missing' not found" in result.output
    assert "morning" in result.output
