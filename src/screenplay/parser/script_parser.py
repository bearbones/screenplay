"""Parse YAML screenplay files into model objects."""

from __future__ import annotations

import re
from datetime import timedelta
from pathlib import Path

import yaml

from screenplay.model.script import Beat, Character, Screenplay, Scene, Timing


def parse_file(path: str | Path) -> Screenplay:
    """Load a screenplay from a YAML file."""
    with open(path) as f:
        data = yaml.safe_load(f)
    return parse_dict(data)


def parse_dict(data: dict) -> Screenplay:
    """Parse a screenplay from a raw dict (already loaded from YAML)."""
    characters = {
        name: _parse_character(name, char_data)
        for name, char_data in data.get("characters", {}).items()
    }
    scenes = [_parse_scene(s) for s in data.get("scenes", [])]
    return Screenplay(
        title=data.get("title", "Untitled"),
        characters=characters,
        scenes=scenes,
    )


def _parse_character(name: str, data: dict) -> Character:
    return Character(
        name=name,
        display_name=data.get("display_name", name),
        avatar_url=data.get("avatar_url"),
        personality=data.get("personality"),
    )


def _parse_scene(data: dict) -> Scene:
    beats = [_parse_beat(b) for b in data.get("beats", [])]
    return Scene(
        name=data["name"],
        mode=data.get("mode", "scripted"),
        channel=data.get("channel"),
        beats=beats,
        director_prompt=data.get("director_prompt"),
        max_turns=data.get("max_turns"),
    )


def _parse_beat(data: dict) -> Beat:
    timing = _parse_timing(data)
    return Beat(
        character=data["character"],
        timing=timing,
        channel=data.get("channel"),
        thread=data.get("thread"),
        text=data.get("text"),
        typing=data.get("typing"),
        reaction=data.get("react"),
        target=data.get("target"),
        typing_duration=data.get("typing_duration"),
        label=data.get("label"),
    )


def _parse_timing(data: dict) -> Timing:
    """Parse 'at' (absolute) or 'after' (relative) timing from beat data."""
    if "at" in data:
        return Timing(offset=_parse_time_string(data["at"]), relative=False)
    elif "after" in data:
        return Timing(offset=_parse_duration_string(data["after"]), relative=True)
    else:
        # Default: immediately after previous beat (0s relative)
        return Timing(offset=timedelta(0), relative=True)


def _parse_time_string(s: str) -> timedelta:
    """Parse 'M:SS' or 'H:MM:SS' format into a timedelta."""
    parts = s.split(":")
    if len(parts) == 2:
        minutes, seconds = int(parts[0]), float(parts[1])
        return timedelta(minutes=minutes, seconds=seconds)
    elif len(parts) == 3:
        hours, minutes, seconds = int(parts[0]), int(parts[1]), float(parts[2])
        return timedelta(hours=hours, minutes=minutes, seconds=seconds)
    else:
        raise ValueError(f"Invalid time format: {s!r} (expected M:SS or H:MM:SS)")


def _parse_duration_string(s: str) -> timedelta:
    """Parse '3s', '1.5m', '500ms' into a timedelta."""
    m = re.fullmatch(r"(\d+(?:\.\d+)?)\s*(ms|s|m)", s.strip())
    if not m:
        raise ValueError(f"Invalid duration format: {s!r} (expected e.g. '3s', '1.5m', '500ms')")
    value = float(m.group(1))
    unit = m.group(2)
    if unit == "ms":
        return timedelta(milliseconds=value)
    elif unit == "s":
        return timedelta(seconds=value)
    elif unit == "m":
        return timedelta(minutes=value)
    raise ValueError(f"Unknown unit: {unit}")
