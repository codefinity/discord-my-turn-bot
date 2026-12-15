"""Looks up server members in Discord (driven adapter for the MemberDirectory port)."""

import discord

from bot.core.ports.driven.member_directory import MemberDirectory, ServerMember


class DiscordMemberDirectory(MemberDirectory):
    def __init__(self, client: discord.Client) -> None:
        self._client = client

    async def get_member(self, *, guild_id: int, member_id: int) -> ServerMember | None:
        guild = self._client.get_guild(guild_id)
        if guild is None:
            return None
        # The bot has no members intent, so few members are cached: ask Discord.
        member = guild.get_member(member_id)
        if member is None:
            try:
                member = await guild.fetch_member(member_id)
            except discord.NotFound:
                return None
        return ServerMember(member_id=member.id, is_bot=member.bot)
