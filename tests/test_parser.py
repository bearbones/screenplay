"""Tests for the YAML script parser."""

from datetime import timedelta

from screenplay.parser.script_parser import (
    parse_dict,
    _parse_duration_string,
    _parse_time_string,
)


class TestParseTimeString:
    def test_minutes_seconds(self):
        assert _parse_time_string("0:00") == timedelta(0)
        assert _parse_time_string("1:30") == timedelta(minutes=1, seconds=30)

    def test_hours_minutes_seconds(self):
        assert _parse_time_string("1:02:30") == timedelta(hours=1, minutes=2, seconds=30)

    def test_fractional_seconds(self):
        assert _parse_time_string("0:01.5") == timedelta(seconds=1.5)


class TestParseDurationString:
    def test_seconds(self):
        assert _parse_duration_string("3s") == timedelta(seconds=3)

    def test_fractional_seconds(self):
        assert _parse_duration_string("1.5s") == timedelta(seconds=1.5)

    def test_milliseconds(self):
        assert _parse_duration_string("500ms") == timedelta(milliseconds=500)

    def test_minutes(self):
        assert _parse_duration_string("1.5m") == timedelta(minutes=1.5)

    def test_whitespace(self):
        assert _parse_duration_string("  3s  ") == timedelta(seconds=3)


class TestParseDict:
    def test_minimal_screenplay(self):
        data = {
            "title": "Test",
            "characters": {
                "alice": {"display_name": "Alice"},
            },
            "scenes": [
                {
                    "name": "scene1",
                    "channel": "#test",
                    "beats": [
                        {"character": "alice", "at": "0:00", "text": "Hello"},
                    ],
                }
            ],
        }
        sp = parse_dict(data)
        assert sp.title == "Test"
        assert "alice" in sp.characters
        assert sp.characters["alice"].display_name == "Alice"
        assert len(sp.scenes) == 1
        assert sp.scenes[0].name == "scene1"
        assert len(sp.scenes[0].beats) == 1

    def test_beat_timing_absolute(self):
        data = {
            "title": "Test",
            "scenes": [
                {
                    "name": "s",
                    "beats": [
                        {"character": "a", "at": "1:30", "text": "hi"},
                    ],
                }
            ],
        }
        sp = parse_dict(data)
        beat = sp.scenes[0].beats[0]
        assert beat.timing.relative is False
        assert beat.timing.offset == timedelta(minutes=1, seconds=30)

    def test_beat_timing_relative(self):
        data = {
            "title": "Test",
            "scenes": [
                {
                    "name": "s",
                    "beats": [
                        {"character": "a", "after": "3s", "text": "hi"},
                    ],
                }
            ],
        }
        sp = parse_dict(data)
        beat = sp.scenes[0].beats[0]
        assert beat.timing.relative is True
        assert beat.timing.offset == timedelta(seconds=3)

    def test_beat_default_timing(self):
        data = {
            "title": "Test",
            "scenes": [
                {
                    "name": "s",
                    "beats": [
                        {"character": "a", "text": "hi"},
                    ],
                }
            ],
        }
        sp = parse_dict(data)
        beat = sp.scenes[0].beats[0]
        assert beat.timing.relative is True
        assert beat.timing.offset == timedelta(0)

    def test_reaction_beat(self):
        data = {
            "title": "Test",
            "scenes": [
                {
                    "name": "s",
                    "beats": [
                        {"character": "a", "at": "0:05", "react": "heart", "target": "msg1"},
                    ],
                }
            ],
        }
        sp = parse_dict(data)
        beat = sp.scenes[0].beats[0]
        assert beat.reaction == "heart"
        assert beat.target == "msg1"

    def test_improv_scene(self):
        data = {
            "title": "Test",
            "scenes": [
                {
                    "name": "improv1",
                    "mode": "improv",
                    "channel": "#stage",
                    "director_prompt": "A tense conversation.",
                    "max_turns": 10,
                }
            ],
        }
        sp = parse_dict(data)
        scene = sp.scenes[0]
        assert scene.mode == "improv"
        assert scene.director_prompt == "A tense conversation."
        assert scene.max_turns == 10

    def test_character_personality(self):
        data = {
            "title": "Test",
            "characters": {
                "bob": {
                    "display_name": "Bob",
                    "personality": "Quiet and thoughtful",
                },
            },
            "scenes": [],
        }
        sp = parse_dict(data)
        assert sp.characters["bob"].personality == "Quiet and thoughtful"
