"""Data model for screenplay scripts: characters, beats, scenes, and screenplays."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import timedelta


@dataclass
class Character:
    name: str
    display_name: str
    avatar_url: str | None = None
    personality: str | None = None  # Used in improv mode


@dataclass
class Timing:
    """Offset from scene start (absolute) or from previous beat (relative)."""

    offset: timedelta
    relative: bool = False


@dataclass
class Beat:
    """A single scripted action within a scene.

    Exactly one of (text, reaction, typing_duration) should be set.
    When text is set, an optional typing field can precede the message
    with a typing indicator.
    """

    character: str
    timing: Timing
    channel: str | None = None
    thread: str | None = None
    # Message
    text: str | None = None
    typing: float | None = None  # seconds of typing indicator before text
    # Reaction
    reaction: str | None = None
    target: str | None = None  # label of beat to react to
    # Standalone typing indicator
    typing_duration: float | None = None
    # Cross-reference label
    label: str | None = None


@dataclass
class Scene:
    name: str
    mode: str = "scripted"  # "scripted" or "improv"
    channel: str | None = None  # default channel for beats
    beats: list[Beat] = field(default_factory=list)
    # Improv-only
    director_prompt: str | None = None
    max_turns: int | None = None


@dataclass
class Screenplay:
    title: str
    characters: dict[str, Character] = field(default_factory=dict)
    scenes: list[Scene] = field(default_factory=list)
