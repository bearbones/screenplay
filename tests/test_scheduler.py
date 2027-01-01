"""Tests for the scheduler."""

import asyncio
import math
import random
from pathlib import Path
from unittest.mock import patch

import pytest

from screenplay.bridge.console import ConsoleBridge
from screenplay.engine.scheduler import Scheduler
from screenplay.engine.scripted import resolve_scene
from screenplay.model.events import (
    AddReactionEvent,
    ChannelRef,
    PlaybackEvent,
    SendMessageEvent,
    ShowTypingEvent,
)
from screenplay.parser.script_parser import parse_file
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


class _FakeClock:
    def __init__(self, start: float = 100.0) -> None:
        self.start = start
        self.now = start
        self.sleeps: list[float] = []

    def time(self) -> float:
        return self.now

    async def sleep(self, delay: float) -> None:
        if not math.isfinite(delay):
            raise AssertionError(f"Scheduler attempted non-finite sleep: {delay!r}")
        self.sleeps.append(delay)
        if delay > 0:
            self.now += delay


class _TimedBridge(RecordingBridge):
    def __init__(self, clock: _FakeClock, dispatch_cost: float = 0.0) -> None:
        super().__init__()
        self.clock = clock
        self.dispatch_cost = dispatch_cost
        self.timed_calls: list[tuple[float, tuple]] = []
        self._seq = 0

    async def send_message(self, character: str, channel: ChannelRef, text: str) -> str:
        t = self.clock.time() - self.clock.start
        self._seq += 1
        msg_id = f"msg_{self._seq}"
        call = ("send_message", character, channel.channel_id, text, msg_id)
        self.calls.append(call)
        self.timed_calls.append((t, call))
        self.clock.now += self.dispatch_cost
        return msg_id

    async def show_typing(self, character: str, channel: ChannelRef, duration_s: float) -> None:
        t = self.clock.time() - self.clock.start
        call = ("show_typing", character, channel.channel_id, duration_s)
        self.calls.append(call)
        self.timed_calls.append((t, call))
        self.clock.now += self.dispatch_cost

    async def add_reaction(
        self, character: str, channel: ChannelRef, message_id: str, emoji: str
    ) -> None:
        t = self.clock.time() - self.clock.start
        call = ("add_reaction", character, channel.channel_id, message_id, emoji)
        self.calls.append(call)
        self.timed_calls.append((t, call))
        self.clock.now += self.dispatch_cost


async def _run_with_fake_clock(
    scheduler: Scheduler, events: list[PlaybackEvent], clock: _FakeClock
) -> None:
    loop = asyncio.get_running_loop()
    with (
        patch.object(loop, "time", side_effect=clock.time),
        patch("asyncio.sleep", side_effect=clock.sleep),
    ):
        await scheduler.run(events)


@pytest.mark.asyncio
async def test_cancel_stops_dispatch_immediately(channel):
    clock = _FakeClock()
    bridge = _TimedBridge(clock)
    events = [
        SendMessageEvent(fire_at=1.0, character="a", channel=channel, text="first"),
        SendMessageEvent(fire_at=2.0, character="b", channel=channel, text="second"),
        SendMessageEvent(fire_at=3.0, character="c", channel=channel, text="third"),
    ]
    sleep_calls = 0

    async def cancel_on_second_sleep(delay: float) -> None:
        nonlocal sleep_calls
        sleep_calls += 1
        if sleep_calls == 2:
            raise asyncio.CancelledError()
        clock.now += delay

    scheduler = Scheduler(bridge)
    loop = asyncio.get_running_loop()
    with (
        patch.object(loop, "time", side_effect=clock.time),
        patch("asyncio.sleep", side_effect=cancel_on_second_sleep),
    ):
        with pytest.raises(asyncio.CancelledError):
            await scheduler.run(events)

    assert len(bridge.calls) == 1
    assert bridge.calls[0][3] == "first"


@pytest.mark.asyncio
async def test_seeded_random_order_stability_and_labels(channel):
    rng = random.Random(20270103)
    for _ in range(150):
        n = rng.randint(0, 25)
        events: list[PlaybackEvent] = []
        # Create dense ties alongside arbitrary timestamps
        for idx in range(n):
            t = rng.choice([0.0, 0.5, 1.0, 2.0, round(rng.uniform(0.0, 6.0), 2)])
            kind = rng.choice(["msg", "typing", "react"])
            if kind == "msg":
                ev = SendMessageEvent(
                    fire_at=t, character=f"c{idx}", channel=channel, text=f"m{idx}"
                )
                ev._label = f"lbl_{idx}"  # type: ignore[attr-defined]
            elif kind == "typing":
                ev = ShowTypingEvent(
                    fire_at=t,
                    character=f"c{idx}",
                    channel=channel,
                    duration_s=round(rng.uniform(0.0, 2.0), 2),
                )
            else:
                ev = AddReactionEvent(
                    fire_at=t,
                    character=f"c{idx}",
                    channel=channel,
                    target_message_id=f"raw_{idx}",
                    emoji="ok",
                )
            events.append(ev)

        # Add a reaction guaranteed to follow a labeled message if one exists
        labeled = [e for e in events if isinstance(e, SendMessageEvent)]
        if labeled:
            target_msg = rng.choice(labeled)
            events.append(
                AddReactionEvent(
                    fire_at=target_msg.fire_at + 0.5,
                    character="reactor",
                    channel=channel,
                    target_message_id=target_msg._label,  # type: ignore[attr-defined]
                    emoji="heart",
                )
            )

        original_order = list(events)
        clock = _FakeClock()
        bridge = _TimedBridge(clock, dispatch_cost=rng.choice([0.0, 0.05, 0.25]))
        scheduler = Scheduler(bridge)
        await _run_with_fake_clock(scheduler, events, clock)

        # Caller list must not be mutated
        assert events == original_order

        # Exact-once delivery in stable time order
        expected = sorted(enumerate(events), key=lambda pair: (pair[1].fire_at, pair[0]))
        assert len(bridge.timed_calls) == len(expected)

        prev_fire_at = -1.0
        prev_dispatch_t = -1.0
        for (dispatch_t, call), (_, exp_ev) in zip(bridge.timed_calls, expected):
            assert exp_ev.fire_at >= prev_fire_at
            assert dispatch_t >= prev_dispatch_t - 1e-9
            assert dispatch_t >= exp_ev.fire_at - 1e-9
            assert call[1] == exp_ev.character
            if call[1] == "reactor":
                assert call[3] == scheduler.message_ids[exp_ev.target_message_id]
            prev_fire_at = exp_ev.fire_at
            prev_dispatch_t = dispatch_t


@pytest.mark.asyncio
async def test_example_screenplay_end_to_end_with_fake_clock():
    example = Path(__file__).resolve().parents[1] / "scripts" / "example.screenplay.yaml"
    sp = parse_file(example)
    clock = _FakeClock()
    bridge = _TimedBridge(clock)
    events = await resolve_scene(sp.scenes[0], bridge)
    scheduler = Scheduler(bridge)
    await _run_with_fake_clock(scheduler, events, clock)

    assert len(bridge.timed_calls) == 20
    assert (clock.time() - clock.start) == pytest.approx(24.6)

    msg_ids_by_text = {call[3]: call[4] for _, call in bridge.timed_calls if call[0] == "send_message"}
    reactions = [call for _, call in bridge.timed_calls if call[0] == "add_reaction"]
    assert len(reactions) == 2
    assert reactions[0][3] == msg_ids_by_text["sure"]
    assert reactions[0][4] == "heart"
    assert reactions[1][3] == msg_ids_by_text["that'll be six fifty"]
    assert reactions[1][4] == "pray"


@pytest.mark.asyncio
async def test_dispatch_time_counts_toward_next_deadline(channel):
    clock = _FakeClock()
    bridge = _TimedBridge(clock, dispatch_cost=0.25)
    events = [
        ShowTypingEvent(fire_at=0.0, character="a", channel=channel, duration_s=1.0),
        SendMessageEvent(fire_at=1.0, character="a", channel=channel, text="hi"),
    ]
    await _run_with_fake_clock(Scheduler(bridge), events, clock)

    assert [t for t, _ in bridge.timed_calls] == [0.0, 1.0]


@pytest.mark.asyncio
async def test_cancel_during_bridge_call_stops_playback(bridge, channel):
    events = [
        ShowTypingEvent(fire_at=0.0, character="a", channel=channel, duration_s=1.0),
        SendMessageEvent(fire_at=0.0, character="b", channel=channel, text="next"),
    ]
    with patch.object(bridge, "show_typing", side_effect=asyncio.CancelledError):
        with pytest.raises(asyncio.CancelledError):
            await Scheduler(bridge).run(events)

    assert bridge.calls == []


@pytest.mark.asyncio
async def test_console_reaction_shows_thread_and_target(capsys):
    event = AddReactionEvent(
        fire_at=0.0,
        character="alice",
        channel=ChannelRef(channel_id="#chat", thread_id="t1"),
        target_message_id="msg42",
        emoji="heart",
    )
    await Scheduler(ConsoleBridge()).run([event])

    assert "#chat/t1 | alice reacted :heart: to msg42" in capsys.readouterr().out
