"""Port for who is in which voice channel."""

from abc import ABC, abstractmethod


class VoicePresence(ABC):
    @abstractmethod
    async def voice_channel_of(self, *, guild_id: int, member_id: int) -> int | None:
        """Return the ID of the voice channel the member is in, or None if they are in none."""

    @abstractmethod
    async def members_in(self, *, guild_id: int, voice_channel_id: int) -> frozenset[int]:
        """Return the IDs of the members in the voice channel. Empty if it no longer exists."""
