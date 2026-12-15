"""The Discord client: receives events and interactions from Discord and hands them to the core (driving adapter)."""

import logging
from collections.abc import Awaitable

import discord
from discord import app_commands

from bot.adapters.driving.discord.session_runner import SessionRunner
from bot.adapters.driving.discord.ui.messages import report_failure
from bot.adapters.driving.discord.ui.notices import Notice
from bot.adapters.driving.discord.ui.open_session import myturn
from bot.adapters.driving.discord.ui.session_panel import SessionPanelView
from bot.adapters.driving.discord.use_cases import UseCases

log = logging.getLogger(__name__)


class MyTurnClient(discord.Client):
    def __init__(self) -> None:
        intents = discord.Intents.none()
        # Channels and threads, so the bot knows where it can post and notices
        # deleted ones. Slash commands and buttons need no intent.
        intents.guilds = True
        # New messages, so the session's card moves back to the bottom of the
        # channel when someone posts. Only their IDs are used: the bot doesn't
        # need, and doesn't ask for, the privileged Message Content intent.
        intents.guild_messages = True
        # Who is in which voice channel: only members in a session's voice
        # channel can join its queue, and members who left it are skipped.
        intents.voice_states = True
        # The bot never looks up a message, so it keeps none in memory.
        super().__init__(intents=intents, max_messages=None)
        self.tree = app_commands.CommandTree(self)
        self.tree.error(_on_command_error)
        self._use_cases: UseCases | None = None
        # The runner of each running session, by channel. Each holds the task
        # that moves its session along; asyncio keeps only weak references to
        # tasks, so they are kept here until they finish. A restart loses them,
        # and with them every running session.
        self._runners: dict[int, SessionRunner] = {}

    # The use cases need a MemberDirectory, which needs this client, so main.py
    # sets them after creating the client instead of passing them in.
    @property
    def use_cases(self) -> UseCases:
        if self._use_cases is None:
            raise RuntimeError("main.py must set use_cases before the bot starts")
        return self._use_cases

    @use_cases.setter
    def use_cases(self, use_cases: UseCases) -> None:
        self._use_cases = use_cases

    async def setup_hook(self) -> None:
        # Handle clicks on every card, including those posted before a restart.
        self.add_view(SessionPanelView())
        self.tree.add_command(myturn)
        commands = await self.tree.sync()
        log.info("Registered the commands %s", ", ".join(f"/{command.name}" for command in commands))

    async def on_ready(self) -> None:
        log.info("Connected as %s, in %d servers", self.user, len(self.guilds))
        # Sessions that were running when the bot stopped have ended.
        await _log_failure(
            "record the end of interrupted sessions", self.use_cases.end_interrupted_sessions.execute()
        )

    async def on_message(self, message: discord.Message) -> None:
        if self.user is not None and message.author.id == self.user.id:
            return  # the card itself, or a summary
        runner = self._runners.get(message.channel.id)
        if runner is not None:
            runner.message_posted(message.id)

    async def on_guild_channel_delete(self, channel: discord.abc.GuildChannel) -> None:
        await self._abort(channel.id)

    async def on_raw_thread_delete(self, payload: discord.RawThreadDeleteEvent) -> None:
        await self._abort(payload.thread_id)

    async def _abort(self, channel_id: int) -> None:
        """End the session of a channel that no longer exists, if it had one."""
        await _log_failure(
            "end the session of a deleted channel", self.use_cases.abort_session.execute(channel_id)
        )
        self.wake_session(channel_id)

    async def run_session(self, channel: discord.abc.Messageable, channel_id: int) -> None:
        """Post the card of the session just opened in the channel, and start running it.

        Raises discord.HTTPException if the card cannot be posted, and
        LookupError if the channel has no session.
        """
        view = await self.use_cases.get_session.execute(channel_id)
        if view is None:
            raise LookupError(f"Channel {channel_id} has no session")
        runner = SessionRunner(
            use_cases=self.use_cases,
            channel_id=channel_id,
            channel=channel,
            on_done=self._forget_runner,
        )
        await runner.post_card(view)
        self._runners[channel_id] = runner
        runner.start()

    def wake_session(self, channel_id: int) -> None:
        """Have the channel's session brought up to date now, because a command changed it."""
        runner = self._runners.get(channel_id)
        if runner is not None:
            runner.wake()

    def announce(self, channel_id: int, notice: Notice) -> None:
        """Show a notice on the card of the channel's session, mentioning the members it is for."""
        runner = self._runners.get(channel_id)
        if runner is not None:
            runner.notify(notice)

    def _forget_runner(self, runner: SessionRunner) -> None:
        # A newer session in the same channel has its own runner: keep that one.
        if self._runners.get(runner.channel_id) is runner:
            del self._runners[runner.channel_id]


async def _on_command_error(
    interaction: discord.Interaction, error: app_commands.AppCommandError
) -> None:
    if isinstance(error, app_commands.CommandInvokeError):
        await report_failure(interaction, error.original)
    else:
        await report_failure(interaction, error)


async def _log_failure(what: str, work: Awaitable[None]) -> None:
    """Run one piece of housekeeping, logging a failure so the next piece still runs."""
    try:
        await work
    except Exception:
        log.exception("Could not %s", what)
