"""Discord UI for opening a session: the /myturn command, and the popup that asks for the session's time.

The member who uses the command becomes the session's moderator. The session
is for the members of a voice channel: the channel itself, if the command is
used in a voice channel's text chat, or else the voice channel the moderator
is in. The popup asks for the session's total time; turns have no time of
their own. Once the moderator submits it, the bot posts the session's card
in the channel. Members then join the queue, the moderator clicks Start
session on the card, and gives the turn to each member with Next.
"""

import logging
from typing import cast

import discord
from discord import app_commands

from bot.adapters.driving.discord.ui.messages import client_of, refuse, reply, report_failure
from bot.core.domain.errors import DomainError, ModeratorNotInVoice, SessionAlreadyRunning
from bot.core.domain.turn_session import MAX_SESSION_TIME, MIN_SESSION_TIME, START_TIME_LIMIT
from bot.core.ports.driving.commands.turn_session import OpenSessionRequest

log = logging.getLogger(__name__)

_THREADS = {
    discord.ChannelType.public_thread,
    discord.ChannelType.private_thread,
    discord.ChannelType.news_thread,
}


def in_voice_channel(interaction: discord.Interaction) -> bool:
    """Whether the command was used in a voice channel's text chat."""
    return isinstance(interaction.channel, discord.VoiceChannel | discord.StageChannel)


def missing_permissions(interaction: discord.Interaction) -> list[str]:
    """The permissions the bot needs in this channel to run a session, and doesn't have."""
    permissions = interaction.app_permissions
    if getattr(interaction.channel, "type", None) in _THREADS:
        send = ("Send Messages in Threads", permissions.send_messages_in_threads)
    else:
        send = ("Send Messages", permissions.send_messages)
    needed = [("View Channel", permissions.view_channel), send, ("Embed Links", permissions.embed_links)]
    return [name for name, granted in needed if not granted]


@app_commands.command(
    name="myturn",
    description="Open a session in this channel where you, the moderator, give each member their turn.",
)
@app_commands.guild_only()
async def myturn(interaction: discord.Interaction) -> None:
    missing = missing_permissions(interaction)
    if missing:
        await reply(
            interaction,
            "I can't run a session in this channel, because I'm missing these permissions "
            f"here: {', '.join(missing)}. Ask a server admin to give them to me.",
        )
        return
    channel_id = cast(int, interaction.channel_id)
    if await client_of(interaction).use_cases.get_session.execute(channel_id) is not None:
        await refuse(interaction, SessionAlreadyRunning())
        return
    # Checked again when the popup is submitted. Checking now saves the
    # moderator from filling it in for nothing.
    voice = getattr(interaction.user, "voice", None)
    if not in_voice_channel(interaction) and (voice is None or voice.channel is None):
        await refuse(interaction, ModeratorNotInVoice())
        return
    await interaction.response.send_modal(OpenSessionModal())


class OpenSessionModal(discord.ui.Modal, title="My Turn"):
    """The popup that asks for the session's total time."""

    def __init__(self) -> None:
        super().__init__()
        self.session_time: discord.ui.TextInput = discord.ui.TextInput(
            placeholder="30", min_length=1, max_length=7
        )
        min_minutes = int(MIN_SESSION_TIME.total_seconds() // 60)
        max_minutes = int(MAX_SESSION_TIME.total_seconds() // 60)
        self.add_item(
            discord.ui.Label(
                text="Total time of the session",
                description=f"In minutes, from {min_minutes} to {max_minutes}. Turns aren't timed.",
                component=self.session_time,
            )
        )

    async def on_submit(self, interaction: discord.Interaction) -> None:
        # Posting the card can take longer than the 3 seconds Discord allows for a reply.
        await interaction.response.defer(ephemeral=True, thinking=True)
        channel_id = cast(int, interaction.channel_id)
        request = OpenSessionRequest(
            session_id=interaction.id,
            guild_id=cast(int, interaction.guild_id),
            channel_id=channel_id,
            channel_is_voice=in_voice_channel(interaction),
            actor_id=interaction.user.id,
            session_time=self.session_time.value,
        )
        client = client_of(interaction)
        try:
            await client.use_cases.open_session.execute(request)
        except DomainError as error:
            await refuse(interaction, error)
            return

        channel = interaction.channel
        try:
            if not isinstance(channel, discord.abc.Messageable):
                raise LookupError(f"Channel {channel_id} cannot be posted in")
            await client.run_session(channel, channel_id)
        except (discord.HTTPException, LookupError):
            log.exception("Could not post the card of the session in channel %s", channel_id)
            # A session nobody can see or join must not run.
            await client.use_cases.abort_session.execute(channel_id)
            await reply(
                interaction,
                "I couldn't post the session in this channel, so I've cancelled it. "
                "Check that I can send messages and embed links here.",
            )
            return

        minutes = int(START_TIME_LIMIT.total_seconds() // 60)
        await reply(
            interaction,
            "Your session is open, and you're its moderator. When members have joined the queue, "
            "click **Start session** on the card to start the countdown, then **Next** to give the "
            "turn to each member in the queue, one at a time. "
            f"If you don't start it within {minutes} minutes, it's cancelled.",
        )

    async def on_error(self, interaction: discord.Interaction, error: Exception, /) -> None:
        await report_failure(interaction, error)
