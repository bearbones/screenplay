"""CLI entry point for screenplay."""

from __future__ import annotations

import asyncio
from pathlib import Path

import click

from screenplay.bridge.console import ConsoleBridge
from screenplay.engine.scheduler import Scheduler
from screenplay.engine.scripted import resolve_scene
from screenplay.parser.script_parser import parse_file


@click.group()
def main() -> None:
    """Screenplay: interactive story platform for chat."""


@main.command()
@click.argument("script", type=click.Path(exists=True, path_type=Path))
@click.option("--scene", "-s", default=None, help="Play a specific scene by name (default: all scripted scenes)")
def play(script: Path, scene: str | None) -> None:
    """Play a screenplay script using the console bridge."""
    asyncio.run(_play(script, scene))


async def _play(script_path: Path, scene_name: str | None) -> None:
    screenplay = parse_file(script_path)
    bridge = ConsoleBridge()

    # Set up characters
    for char in screenplay.characters.values():
        await bridge.ensure_character(char.name, char.display_name, char.avatar_url)

    # Select scenes to play
    if scene_name:
        scenes = [s for s in screenplay.scenes if s.name == scene_name]
        if not scenes:
            available = [s.name for s in screenplay.scenes]
            raise click.ClickException(f"Scene {scene_name!r} not found. Available: {available}")
    else:
        scenes = [s for s in screenplay.scenes if s.mode == "scripted"]

    print()
    for i, scene_obj in enumerate(scenes):
        if i > 0:
            print()
        print(f"--- Scene: {scene_obj.name} ---")
        print()

        events = await resolve_scene(scene_obj, bridge)
        scheduler = Scheduler(bridge)
        await scheduler.run(events)

    print()
    print("--- End ---")
