"""Finds who is in which voice channel in Discord (driven adapter for the VoicePresence port).

It reads discord.py's cache of voice states, which the voice_states intent
keeps up to date, so it never waits for Discord.
"""

import discord

from bot.core.ports.driven.voice_presence import VoicePresence


class DiscordVoicePresence(VoicePresence):
    def __init__(self, client: discord.Client) -> None:
        self._client = client

    async def voice_channel_of(self, *, guild_id: int, member_id: int) -> int | None:
        guild = self._client.get_guild(guild_id)
        if guild is None:
            return None
        for channel in (*guild.voice_channels, *guild.stage_channels):
            if member_id in channel.voice_states:
                return channel.id
        return None

    async def members_in(self, *, guild_id: int, voice_channel_id: int) -> frozenset[int]:
        guild = self._client.get_guild(guild_id)
        channel = guild.get_channel(voice_channel_id) if guild is not None else None
        if not isinstance(channel, discord.VoiceChannel | discord.StageChannel):
            return frozenset()
        return frozenset(channel.voice_states)
