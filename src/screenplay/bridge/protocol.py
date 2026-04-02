"""Abstract platform bridge protocol.

Every chat platform (Matrix, Discord, Slack, etc.) implements this interface.
The engine and scheduler only interact with bridges through this ABC.
"""

from __future__ import annotations

from abc import ABC, abstractmethod

from screenplay.model.events import ChannelRef


class PlatformBridge(ABC):
    """The platform-agnostic interface for chat operations."""

    @abstractmethod
    async def send_message(self, character: str, channel: ChannelRef, text: str) -> str:
        """Post a message as the given character. Returns a platform message ID."""
        ...

    @abstractmethod
    async def show_typing(self, character: str, channel: ChannelRef, duration_s: float) -> None:
        """Display a typing indicator for the character in the channel."""
        ...

    @abstractmethod
    async def add_reaction(
        self, character: str, channel: ChannelRef, message_id: str, emoji: str
    ) -> None:
        """Add a reaction to an existing message."""
        ...

    @abstractmethod
    async def ensure_character(self, character: str, display_name: str, avatar_url: str | None = None) -> None:
        """Ensure the character's account exists and is ready.

        Called during setup before any scene plays. Implementations handle
        login, display name/avatar setup, and room joins.
        """
        ...

    @abstractmethod
    async def resolve_channel(self, name: str) -> ChannelRef:
        """Resolve a human-readable channel name to a ChannelRef."""
        ...
