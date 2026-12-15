"""Replies, error handling and formatting shared by the Discord UI."""

import logging
import math
from datetime import timedelta
from typing import TYPE_CHECKING, cast

import discord

from bot.core.domain.errors import (
    AlreadyInQueue,
    AlreadyModerator,
    AlreadyStarted,
    BotCannotModerate,
    DomainError,
    InvalidExtension,
    InvalidSessionTime,
    ModeratorNotInVoice,
    NoSessionHere,
    NotAServerMember,
    NotInQueue,
    NotInVoiceChannel,
    NotStartedYet,
    NotTheModerator,
    QueueClosed,
    QueueIsEmpty,
    SessionAlreadyRunning,
)
from bot.core.domain.turn_session import MAX_SESSION_TIME, MIN_EXTENSION, MIN_SESSION_TIME

if TYPE_CHECKING:
    from bot.adapters.driving.discord.client import MyTurnClient

log = logging.getLogger(__name__)


def client_of(interaction: discord.Interaction) -> "MyTurnClient":
    return cast("MyTurnClient", interaction.client)


def format_duration(duration: timedelta) -> str:
    """Show a duration as m:ss, or h:mm:ss from an hour, counting a part second as a whole one."""
    total = max(math.ceil(duration.total_seconds()), 0)
    hours, rest = divmod(total, 3600)
    minutes, seconds = divmod(rest, 60)
    if hours:
        return f"{hours}:{minutes:02}:{seconds:02}"
    return f"{minutes}:{seconds:02}"


def _minutes(duration: timedelta) -> int:
    return int(duration.total_seconds() // 60)


def explain(error: DomainError) -> str:
    """Tell the member, in plain words, why the bot refused."""
    match error:
        case InvalidSessionTime():
            return (
                f"Enter the total time in minutes, from {_minutes(MIN_SESSION_TIME)} "
                f"to {_minutes(MAX_SESSION_TIME)}."
            )
        case SessionAlreadyRunning():
            return (
                "A session is already running in this channel. "
                "Wait for it to end, or start one in another channel."
            )
        case ModeratorNotInVoice():
            return (
                "Join the voice channel your group meets in, then use `/myturn` again: "
                "only members in that voice channel can join the queue. Or use the command in "
                "that voice channel's text chat."
            )
        case NoSessionHere():
            return "There's no session running in this channel any more. Use `/myturn` to start one."
        case AlreadyInQueue(position=position):
            return f"You're already in the queue, at number {position}."
        case NotInQueue():
            return "You're not in the queue."
        case QueueClosed():
            return "The moderator has closed the queue, so nobody else can join it."
        case NotInVoiceChannel(voice_channel_id=voice_channel_id):
            return f"Join the voice channel <#{voice_channel_id}> first: only members in it can join the queue."
        case NotTheModerator():
            return "Only the session's moderator can use this button."
        case NotStartedYet():
            return "The session hasn't started yet. Click **Start session** first."
        case AlreadyStarted():
            return "The session has started already."
        case QueueIsEmpty():
            return "Nobody is in the queue. Wait for members to click **Join queue**."
        case AlreadyModerator():
            return "You're already the moderator. Choose someone else."
        case NotAServerMember():
            return "That person isn't a member of this server any more."
        case BotCannotModerate():
            return "A bot can't moderate a session. Choose a person."
        case InvalidExtension(max_extension=max_extension):
            if max_extension < MIN_EXTENSION:
                return (
                    "This session can't be any longer: a session lasts at most "
                    f"{_minutes(MAX_SESSION_TIME) // 60} hours in all."
                )
            return (
                f"Enter the minutes to add, from {_minutes(MIN_EXTENSION)} to {_minutes(max_extension)}. "
                f"A session lasts at most {_minutes(MAX_SESSION_TIME) // 60} hours in all."
            )
        case _:
            return "I couldn't do that."


async def reply(interaction: discord.Interaction, message: str) -> None:
    """Send a reply only the member can see, whether or not the interaction was answered yet."""
    if interaction.response.is_done():
        await interaction.followup.send(message, ephemeral=True)
    else:
        await interaction.response.send_message(message, ephemeral=True)


async def refuse(interaction: discord.Interaction, error: DomainError) -> None:
    await reply(interaction, explain(error))


async def report_failure(interaction: discord.Interaction, error: Exception) -> None:
    """Log an unexpected error and tell the member something went wrong."""
    log.error("Handling an interaction failed", exc_info=error)
    if isinstance(error, discord.Forbidden):
        message = (
            "I'm missing a permission I need for that. "
            "Ask a server admin to check my permissions in this channel."
        )
    else:
        message = "Something went wrong. Please try again."
    try:
        await reply(interaction, message)
    except discord.HTTPException:
        log.warning("Could not tell the member that their interaction failed", exc_info=True)
