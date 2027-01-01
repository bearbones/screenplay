"""Tests for the YAML script parser."""

import datetime
from datetime import timedelta
from pathlib import Path

import pytest

from screenplay.parser.script_parser import (
    _parse_duration_string,
    _parse_time_string,
    parse_dict,
    parse_file,
)


class TestParseTimeString:
    def test_minutes_seconds(self):
        assert _parse_time_string("0:00") == timedelta(0)
        assert _parse_time_string("1:30") == timedelta(minutes=1, seconds=30)

    def test_hours_minutes_seconds(self):
        assert _parse_time_string("1:02:30") == timedelta(hours=1, minutes=2, seconds=30)

    def test_sixty_or_more_seconds_carry_over(self):
        assert _parse_time_string("0:90") == timedelta(seconds=90)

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


class TestParseValidation:
    def test_example_screenplay_file(self):
        example = Path(__file__).resolve().parents[1] / "scripts" / "example.screenplay.yaml"
        sp = parse_file(example)
        assert sp.title == "The Coffee Shop"
        assert set(sp.characters) == {"alice", "bob"}
        assert len(sp.scenes) == 1
        assert sp.scenes[0].name == "morning_rush"
        assert len(sp.scenes[0].beats) == 11

    @pytest.mark.parametrize(
        "yaml_text",
        [
            "",
            "# comment only\n",
            "null\n",
            "- a\n- b\n",
            "just a string\n",
            "title: [unclosed\n",
            "---\ntitle: A\n---\ntitle: B\n",
        ],
    )
    def test_parse_file_rejects_malformed_yaml_with_value_error(self, tmp_path, yaml_text):
        p = tmp_path / "bad.yaml"
        p.write_text(yaml_text)
        with pytest.raises(ValueError):
            parse_file(p)

    @pytest.mark.parametrize(
        "bad_data",
        [
            None,
            [],
            "not a dict",
            {"title": None},
            {"title": False},
            {"title": 1984},
            {"title": datetime.date(2026, 1, 1)},
            {"characters": None},
            {"characters": ["alice"]},
            {"characters": {False: {"display_name": "No"}}},
            {"characters": {"alice": None}},
            {"characters": {"alice": "Alice"}},
            {"characters": {"alice": {"display_name": None}}},
            {"characters": {"alice": {"display_name": 123}}},
            {"characters": {"alice": {"avatar_url": 123}}},
            {"characters": {"alice": {"personality": False}}},
            {"scenes": None},
            {"scenes": {"s1": {}}},
            {"scenes": [None]},
            {"scenes": ["s1"]},
            {"scenes": [{}]},
            {"scenes": [{"name": 123}]},
            {"scenes": [{"name": "s", "mode": "bogus"}]},
            {"scenes": [{"name": "s", "mode": None}]},
            {"scenes": [{"name": "s", "mode": False}]},
            {"scenes": [{"name": "s", "channel": 123}]},
            {"scenes": [{"name": "s", "director_prompt": False}]},
            {"scenes": [{"name": "s", "max_turns": -1}]},
            {"scenes": [{"name": "s", "max_turns": True}]},
            {"scenes": [{"name": "s", "max_turns": "10"}]},
            {"scenes": [{"name": "s", "max_turns": 1.5}]},
            {"scenes": [{"name": "s", "beats": None}]},
            {"scenes": [{"name": "s", "beats": {"a": 1}}]},
            {"scenes": [{"name": "s", "beats": [None]}]},
            {"scenes": [{"name": "s", "beats": [{"text": "hi"}]}]},
            {"scenes": [{"name": "s", "beats": [{"character": False, "text": "hi"}]}]},
            {"scenes": [{"name": "s", "beats": [{"character": "a", "text": False}]}]},
            {"scenes": [{"name": "s", "beats": [{"character": "a", "text": 42}]}]},
            {
                "scenes": [
                    {"name": "s", "beats": [{"character": "a", "text": datetime.date(2026, 1, 1)}]}
                ]
            },
            {"scenes": [{"name": "s", "beats": [{"character": "a", "text": "hi", "label": False}]}]},
            {"scenes": [{"name": "s", "beats": [{"character": "a", "text": "hi", "channel": 1}]}]},
            {"scenes": [{"name": "s", "beats": [{"character": "a", "text": "hi", "thread": 1}]}]},
            {"scenes": [{"name": "s", "beats": [{"character": "a", "react": 123, "target": "m1"}]}]},
            {
                "scenes": [
                    {"name": "s", "beats": [{"character": "a", "react": "heart", "target": 123}]}
                ]
            },
            # Beat action invariants
            {"scenes": [{"name": "s", "beats": [{"character": "a"}]}]},
            {
                "scenes": [
                    {"name": "s", "beats": [{"character": "a", "text": "hi", "react": "heart"}]}
                ]
            },
            {
                "scenes": [
                    {
                        "name": "s",
                        "beats": [{"character": "a", "text": "hi", "typing_duration": 1.0}],
                    }
                ]
            },
            {
                "scenes": [
                    {
                        "name": "s",
                        "beats": [{"character": "a", "react": "heart", "typing_duration": 1.0}],
                    }
                ]
            },
            {
                "scenes": [
                    {"name": "s", "beats": [{"character": "a", "react": "heart", "typing": 1.0}]}
                ]
            },
            # Dual timing
            {
                "scenes": [
                    {
                        "name": "s",
                        "beats": [{"character": "a", "at": "0:01", "after": "2s", "text": "hi"}],
                    }
                ]
            },
            # Invalid typing / typing_duration values
            {"scenes": [{"name": "s", "beats": [{"character": "a", "text": "hi", "typing": -1.0}]}]},
            {
                "scenes": [
                    {"name": "s", "beats": [{"character": "a", "text": "hi", "typing": float("nan")}]}
                ]
            },
            {
                "scenes": [
                    {"name": "s", "beats": [{"character": "a", "text": "hi", "typing": float("inf")}]}
                ]
            },
            {
                "scenes": [
                    {"name": "s", "beats": [{"character": "a", "text": "hi", "typing": True}]}
                ]
            },
            {
                "scenes": [
                    {"name": "s", "beats": [{"character": "a", "text": "hi", "typing": "2s"}]}
                ]
            },
            {
                "scenes": [
                    {"name": "s", "beats": [{"character": "a", "typing_duration": -0.5}]}
                ]
            },
            {
                "scenes": [
                    {"name": "s", "beats": [{"character": "a", "typing_duration": float("nan")}]}
                ]
            },
            {
                "scenes": [
                    {"name": "s", "beats": [{"character": "a", "typing_duration": float("inf")}]}
                ]
            },
            {
                "scenes": [
                    {"name": "s", "beats": [{"character": "a", "typing_duration": False}]}
                ]
            },
        ],
    )
    def test_parse_dict_rejects_malformed_with_value_error(self, bad_data):
        with pytest.raises(ValueError):
            parse_dict(bad_data)

    @pytest.mark.parametrize(
        "bad_time",
        [
            None,
            90,
            1.5,
            False,
            "",
            ":",
            "-1:00",
            "0:-5",
            "1:-30",
            "+1:00",
            "0:nan",
            "0:inf",
            "0:-inf",
            "0:1e5",
            "0:1e309",
            "1_0:3_0",
            "1 : 30",
            "1:30\n",
            "٣:٠٠",
            "99999999999999:00",
        ],
    )
    def test_parse_time_string_rejects_invalid(self, bad_time):
        with pytest.raises(ValueError):
            _parse_time_string(bad_time)

    @pytest.mark.parametrize(
        "bad_dur",
        [
            None,
            3,
            1.5,
            False,
            "",
            "-3s",
            "+3s",
            "3h",
            "3\ns",
            "٣s",
            "nans",
            "infs",
            "999999999999999999s",
            "9" * 400 + "s",
        ],
    )
    def test_parse_duration_string_rejects_invalid(self, bad_dur):
        with pytest.raises(ValueError):
            _parse_duration_string(bad_dur)

    @pytest.mark.parametrize(
        "yaml_text",
        [
            "title: no\nscenes: []\n",
            "title: 2026-01-01\nscenes: []\n",
            "title: 1984\nscenes: []\n",
            "title: T\ncharacters:\n  no:\n    display_name: No\nscenes: []\n",
            "title: T\nscenes:\n  - name: s\n    beats:\n      - character: a\n        at: 1:30\n        text: hi\n",
            "title: T\nscenes:\n  - name: s\n    beats:\n      - character: a\n        at: 0:01.5\n        text: hi\n",
            "title: T\nscenes:\n  - name: s\n    beats:\n      - character: a\n        after: 3\n        text: hi\n",
            "title: T\nscenes:\n  - name: s\n    beats:\n      - character: a\n        text: no\n",
            "title: T\nscenes:\n  - name: s\n    beats:\n      - character: a\n        text: 2026-01-01\n",
            "title: T\nscenes:\n  - name: s\n    beats:\n      - character: a\n        text: hi\n        typing: .nan\n",
            "title: T\nscenes:\n  - name: s\n    beats:\n      - character: a\n        text: hi\n        typing: .inf\n",
        ],
    )
    def test_parse_file_rejects_yaml_surprises(self, tmp_path, yaml_text):
        p = tmp_path / "surprise.yaml"
        p.write_text(yaml_text)
        with pytest.raises(ValueError):
            parse_file(p)
