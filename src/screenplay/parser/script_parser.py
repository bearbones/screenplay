"""Parse YAML screenplay files into model objects."""

from __future__ import annotations

import math
import re
from datetime import timedelta
from pathlib import Path
from typing import Any

import yaml

from screenplay.model.script import Beat, Character, Screenplay, Scene, Timing

_VALID_SCENE_MODES = frozenset({"scripted", "improv"})
_TIME_RE = re.compile(r"^(?:(?P<h>\d+):)?(?P<m>\d+):(?P<s>\d+(?:\.\d+)?)$", re.ASCII)
_DURATION_RE = re.compile(r"^(\d+(?:\.\d+)?)[ \t]*(ms|s|m)$", re.ASCII)


def parse_file(path: str | Path) -> Screenplay:
    """Load a screenplay from a YAML file."""
    with open(path) as f:
        try:
            data = yaml.safe_load(f)
        except yaml.YAMLError as exc:
            raise ValueError(f"Invalid YAML in screenplay file: {exc}") from exc
    return parse_dict(data)


def parse_dict(data: dict) -> Screenplay:
    """Parse a screenplay from a raw dict (already loaded from YAML)."""
    _require_dict(data, "Screenplay root")
    title = _require_str(data["title"], "title") if "title" in data else "Untitled"

    raw_chars = _require_dict(data["characters"], "'characters'") if "characters" in data else {}
    characters = {
        _require_str(name, "character name"): _parse_character(name, char_data)
        for name, char_data in raw_chars.items()
    }

    raw_scenes = data["scenes"] if "scenes" in data else []
    if not isinstance(raw_scenes, list):
        raise ValueError(f"'scenes' must be a list, got {type(raw_scenes).__name__}")
    scenes = [_parse_scene(s) for s in raw_scenes]

    return Screenplay(
        title=title,
        characters=characters,
        scenes=scenes,
    )


def _require_dict(value: Any, field: str) -> dict:
    if not isinstance(value, dict):
        raise ValueError(f"{field} must be a mapping, got {type(value).__name__}")
    return value


def _require_str(value: Any, field: str) -> str:
    if not isinstance(value, str):
        raise ValueError(f"{field} must be a string, got {type(value).__name__}")
    return value


def _optional_str(data: dict, key: str, field: str) -> str | None:
    if key not in data or data[key] is None:
        return None
    return _require_str(data[key], field)


def _optional_non_negative_float(data: dict, key: str, field: str) -> float | None:
    if key not in data or data[key] is None:
        return None
    value = data[key]
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{field} must be a number, got {type(value).__name__}")
    result = float(value)
    if not math.isfinite(result) or result < 0:
        raise ValueError(f"{field} must be a finite non-negative number, got {value!r}")
    return result


def _optional_non_negative_int(data: dict, key: str, field: str) -> int | None:
    if key not in data or data[key] is None:
        return None
    value = data[key]
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{field} must be an integer, got {type(value).__name__}")
    if value < 0:
        raise ValueError(f"{field} must be non-negative, got {value!r}")
    return value


def _parse_character(name: str, data: dict) -> Character:
    _require_dict(data, f"Character {name!r}")
    display_name = (
        _require_str(data["display_name"], f"character {name!r} display_name")
        if "display_name" in data
        else name
    )
    return Character(
        name=name,
        display_name=display_name,
        avatar_url=_optional_str(data, "avatar_url", f"character {name!r} avatar_url"),
        personality=_optional_str(data, "personality", f"character {name!r} personality"),
    )


def _parse_scene(data: dict) -> Scene:
    _require_dict(data, "Scene entry")
    if "name" not in data:
        raise ValueError("Scene is missing required field 'name'")
    name = _require_str(data["name"], "scene 'name'")
    mode = _require_str(data["mode"], f"scene {name!r} 'mode'") if "mode" in data else "scripted"
    if mode not in _VALID_SCENE_MODES:
        raise ValueError(f"Scene {name!r} has invalid mode {mode!r} (expected 'scripted' or 'improv')")
    raw_beats = data["beats"] if "beats" in data else []
    if not isinstance(raw_beats, list):
        raise ValueError(f"Scene {name!r} 'beats' must be a list, got {type(raw_beats).__name__}")
    return Scene(
        name=name,
        mode=mode,
        channel=_optional_str(data, "channel", f"scene {name!r} 'channel'"),
        beats=[_parse_beat(b) for b in raw_beats],
        director_prompt=_optional_str(data, "director_prompt", f"scene {name!r} 'director_prompt'"),
        max_turns=_optional_non_negative_int(data, "max_turns", f"scene {name!r} 'max_turns'"),
    )


def _parse_beat(data: dict) -> Beat:
    _require_dict(data, "Beat entry")
    if "character" not in data:
        raise ValueError("Beat is missing required field 'character'")
    character = _require_str(data["character"], "beat 'character'")
    timing = _parse_timing(data)
    text = _optional_str(data, "text", f"beat for {character!r} 'text'")
    typing = _optional_non_negative_float(data, "typing", f"beat for {character!r} 'typing'")
    reaction = _optional_str(data, "react", f"beat for {character!r} 'react'")
    target = _optional_str(data, "target", f"beat for {character!r} 'target'")
    typing_duration = _optional_non_negative_float(
        data, "typing_duration", f"beat for {character!r} 'typing_duration'"
    )
    action_count = sum(x is not None for x in (text, reaction, typing_duration))
    if action_count != 1:
        raise ValueError(
            f"Beat for {character!r} must set exactly one of (text, react, typing_duration)"
        )
    if typing is not None and text is None:
        raise ValueError(f"Beat for {character!r} can only set 'typing' alongside 'text'")
    return Beat(
        character=character,
        timing=timing,
        channel=_optional_str(data, "channel", f"beat for {character!r} 'channel'"),
        thread=_optional_str(data, "thread", f"beat for {character!r} 'thread'"),
        text=text,
        typing=typing,
        reaction=reaction,
        target=target,
        typing_duration=typing_duration,
        label=_optional_str(data, "label", f"beat for {character!r} 'label'"),
    )


def _parse_timing(data: dict) -> Timing:
    """Parse 'at' (absolute) or 'after' (relative) timing from beat data."""
    if "at" in data and "after" in data:
        raise ValueError("Beat cannot specify both 'at' and 'after'")
    if "at" in data:
        return Timing(offset=_parse_time_string(data["at"]), relative=False)
    elif "after" in data:
        return Timing(offset=_parse_duration_string(data["after"]), relative=True)
    else:
        # Default: immediately after previous beat (0s relative)
        return Timing(offset=timedelta(0), relative=True)


def _parse_time_string(s: str) -> timedelta:
    """Parse 'M:SS' or 'H:MM:SS' format into a timedelta."""
    if not isinstance(s, str):
        raise ValueError(f"Invalid time format: {s!r} (expected M:SS or H:MM:SS)")
    m = _TIME_RE.fullmatch(s.strip(" \t"))
    if not m:
        raise ValueError(f"Invalid time format: {s!r} (expected M:SS or H:MM:SS)")
    hours = int(m.group("h")) if m.group("h") is not None else 0
    minutes = int(m.group("m"))
    seconds = float(m.group("s"))
    try:
        return timedelta(hours=hours, minutes=minutes, seconds=seconds)
    except OverflowError as exc:
        raise ValueError(f"Time offset out of range: {s!r}") from exc


def _parse_duration_string(s: str) -> timedelta:
    """Parse '3s', '1.5m', '500ms' into a timedelta."""
    if not isinstance(s, str):
        raise ValueError(f"Invalid duration format: {s!r} (expected e.g. '3s', '1.5m', '500ms')")
    m = _DURATION_RE.fullmatch(s.strip(" \t"))
    if not m:
        raise ValueError(f"Invalid duration format: {s!r} (expected e.g. '3s', '1.5m', '500ms')")
    value = float(m.group(1))
    if not math.isfinite(value):
        raise ValueError(f"Duration out of range: {s!r}")
    unit = m.group(2)
    try:
        if unit == "ms":
            return timedelta(milliseconds=value)
        elif unit == "s":
            return timedelta(seconds=value)
        elif unit == "m":
            return timedelta(minutes=value)
    except OverflowError as exc:
        raise ValueError(f"Duration out of range: {s!r}") from exc
    raise ValueError(f"Unknown unit: {unit}")
