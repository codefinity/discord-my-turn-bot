"""Starts the bot.

This is the composition root: the only place that reads the configuration and
decides which adapters the core uses.
"""

import asyncio
import os
from dataclasses import dataclass
from pathlib import Path

import discord
from dotenv import load_dotenv

from bot.adapters.driven.discord.member_directory import DiscordMemberDirectory
from bot.adapters.driven.discord.voice_presence import DiscordVoicePresence
from bot.adapters.driven.memory.active_sessions import InMemoryActiveSessions
from bot.adapters.driven.sqlite.session_history import SqliteSessionHistory
from bot.adapters.driven.system.clock import SystemClock
from bot.adapters.driving.discord.client import MyTurnClient
from bot.adapters.driving.discord.use_cases import UseCases
from bot.core.ports.driven.session_history import SessionHistory
from bot.core.use_cases.commands.abort_session import AbortSession
from bot.core.use_cases.commands.advance_session import AdvanceSession
from bot.core.use_cases.commands.end_interrupted_sessions import EndInterruptedSessions
from bot.core.use_cases.commands.end_session import EndSession
from bot.core.use_cases.commands.extend_session import ExtendSession
from bot.core.use_cases.commands.join_queue import JoinQueue
from bot.core.use_cases.commands.leave_queue import LeaveQueue
from bot.core.use_cases.commands.next_turn import NextTurn
from bot.core.use_cases.commands.open_session import OpenSession
from bot.core.use_cases.commands.set_paused import SetPaused
from bot.core.use_cases.commands.set_queue_open import SetQueueOpen
from bot.core.use_cases.commands.start_session import StartSession
from bot.core.use_cases.commands.transfer_moderator import TransferModerator
from bot.core.use_cases.queries.get_moderated_session import GetModeratedSession
from bot.core.use_cases.queries.get_session import GetSession


@dataclass(frozen=True)
class Settings:
    token: str
    database_path: Path


def load_settings() -> Settings:
    """Read the settings from the environment, after loading them from .env."""
    load_dotenv()

    token = os.getenv("DISCORD_TOKEN", "").strip()
    if not token:
        raise SystemExit("DISCORD_TOKEN is not set. Add the bot's token to the .env file.")

    return Settings(
        token=token,
        database_path=Path(os.getenv("DATABASE_PATH", "").strip() or "bot.db"),
    )


def build_use_cases(client: MyTurnClient, history: SessionHistory) -> UseCases:
    sessions = InMemoryActiveSessions()
    members = DiscordMemberDirectory(client)
    voice = DiscordVoicePresence(client)
    clock = SystemClock()
    return UseCases(
        open_session=OpenSession(sessions=sessions, voice=voice, clock=clock),
        join_queue=JoinQueue(sessions=sessions, voice=voice),
        leave_queue=LeaveQueue(sessions=sessions),
        start_session=StartSession(sessions=sessions, history=history, clock=clock),
        next_turn=NextTurn(sessions=sessions, voice=voice),
        set_paused=SetPaused(sessions=sessions, clock=clock),
        set_queue_open=SetQueueOpen(sessions=sessions),
        transfer_moderator=TransferModerator(sessions=sessions, members=members),
        extend_session=ExtendSession(sessions=sessions),
        end_session=EndSession(sessions=sessions, history=history, clock=clock),
        advance_session=AdvanceSession(sessions=sessions, history=history, clock=clock),
        abort_session=AbortSession(sessions=sessions, history=history, clock=clock),
        end_interrupted_sessions=EndInterruptedSessions(sessions=sessions, history=history),
        get_session=GetSession(sessions=sessions),
        get_moderated_session=GetModeratedSession(sessions=sessions),
    )


async def run(settings: Settings) -> None:
    history = await SqliteSessionHistory.open(settings.database_path)
    try:
        client = MyTurnClient()
        client.use_cases = build_use_cases(client, history)
        async with client:
            await client.start(settings.token)
    finally:
        await history.close()


def main() -> None:
    settings = load_settings()
    discord.utils.setup_logging()
    try:
        asyncio.run(run(settings))
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
