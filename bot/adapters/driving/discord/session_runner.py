"""Runs one session from the Discord side: its countdown, its card and its mentions.

The core decides what happens when. The runner calls AdvanceSession when the
core says something is next due, and as soon as a button has changed the
session (wake). Then it shows the result on the session's card: the
session's time counting down, redrawn every COUNTDOWN_STEP seconds, and, once
the session has ended, its summary. Turns are not timed: the moderator gives
them with Next, and the card shows whose turn it is.

The card is the bot's only message in the channel, and it is kept the last
one: when anyone else posts in the channel, the card is posted again below
their message and the old one is deleted, at most once every REPOST_INTERVAL.
What the bot has to tell members (see notices.py) is the text above the
card; the card is posted again to mention them, because editing a message
does not notify anyone.

The runner is the only code that posts or edits the card, so two never race.
"""

import asyncio
import logging
from collections.abc import Callable
from datetime import datetime, timedelta

import discord

from bot.adapters.driving.discord.ui.notices import Notice, heads_up_notice, resumed_notice
from bot.adapters.driving.discord.ui.session_panel import (
    COUNTDOWN_STEP,
    CardButtons,
    final_embed,
    next_redraw,
    panel_embed,
    send_panel,
)
from bot.adapters.driving.discord.use_cases import UseCases
from bot.core.domain.turn_session import MemberWarned, PauseTimedOut, SessionEnded
from bot.core.ports.driving.queries.turn_session import SessionView

log = logging.getLogger(__name__)

# asyncio may wake a task a little before its time. Waking a little after the
# core's due time instead saves calling AdvanceSession once for nothing.
DUE_SLACK = timedelta(milliseconds=50)

# The shortest time between two posts of the card to keep it below messages
# from others, so a busy channel doesn't make the bot hit Discord's rate limits.
REPOST_INTERVAL = timedelta(seconds=2)


class SessionRunner:
    def __init__(
        self,
        *,
        use_cases: UseCases,
        channel_id: int,
        channel: discord.abc.Messageable,
        on_done: Callable[["SessionRunner"], None],
    ) -> None:
        self.channel_id = channel_id
        self._use_cases = use_cases
        self._channel = channel
        self._on_done = on_done
        self._wake = asyncio.Event()
        self._next_due: datetime | None = None
        # The end of the session's countdown the card shows to the second.
        # None before the start, and while the session is paused.
        self._countdown_ends_at: datetime | None = None
        self._task: asyncio.Task[None] | None = None

        # The card, and what it shows, to skip edits that change nothing.
        self._panel: discord.Message | None = None
        # The state the card's buttons were posted for.
        self._panel_buttons = CardButtons()
        self._shown_content: str | None = None
        self._shown_embed: object = None  # Embed.to_dict()
        self._posted_at = discord.utils.utcnow()
        # The latest message someone else posted in the channel.
        self._latest_message_id = 0

        # The text above the card, whether it is still to be posted, and the
        # members it must still mention.
        self._notice: Notice | None = None
        self._notice_posted = True
        self._pings: tuple[int, ...] = ()

    async def post_card(self, view: SessionView) -> None:
        """Post the session's card for the first time. Raises discord.HTTPException if it can't."""
        await self._post(view, panel_embed(view, discord.utils.utcnow()))

    def start(self) -> None:
        self._task = asyncio.create_task(self._run(), name=f"turn-session-{self.channel_id}")

    def wake(self) -> None:
        """Bring the session and its card up to date now, because something changed it."""
        self._wake.set()

    def notify(self, notice: Notice) -> None:
        """Show a notice above the card, and mention its members, as soon as possible."""
        self._add_notice(notice)
        self.wake()

    def message_posted(self, message_id: int) -> None:
        """Someone else posted in the channel, so the card must move back below their message."""
        was_buried = self._buried
        self._latest_message_id = max(self._latest_message_id, message_id)
        if self._buried and not was_buried:
            self.wake()

    @property
    def _buried(self) -> bool:
        """Whether the card is no longer the last message in the channel."""
        # Discord's IDs grow with time, so a later message has a greater ID.
        return self._panel is not None and self._latest_message_id > self._panel.id

    async def _run(self) -> None:
        try:
            while True:
                try:
                    if await self._step():
                        return
                except Exception:
                    log.exception("Could not run the session in channel %s", self.channel_id)
                    self._next_due = None  # try again after one step
                await self._sleep()
        finally:
            self._on_done(self)

    async def _step(self) -> bool:
        """Bring the session up to date and show it. Return True once it has ended."""
        progress = await self._use_cases.advance_session.execute(self.channel_id)
        for event in progress.events:
            match event:
                case MemberWarned():
                    self._add_notice(heads_up_notice(event))
                case PauseTimedOut():
                    self._add_notice(resumed_notice(timed_out=True))
        if progress.next_due is None:
            await self._show_end(progress.ended)
            return True

        self._next_due = progress.next_due
        view = await self._use_cases.get_session.execute(self.channel_id)
        if view is None:
            self.wake()  # It ended in the meantime: the next step shows how.
            return False
        # Nothing to redraw before the start, or while the countdown stands still.
        self._countdown_ends_at = view.ends_at if view.paused_at is None else None
        now = discord.utils.utcnow()
        embed = panel_embed(view, now)
        if self._must_post(view, now):
            await self._post_or_abort(view, embed)
        else:
            await self._redraw(view, embed)
        return False

    async def _sleep(self) -> None:
        """Wait until the core's next due time, the next redraw, the next post, or a wake, whichever comes first."""
        now = discord.utils.utcnow()
        if self._next_due is not None:
            wake_at = self._next_due + DUE_SLACK
        else:
            wake_at = now + timedelta(seconds=COUNTDOWN_STEP)
        if self._countdown_ends_at is not None:
            redraw_at = next_redraw(self._countdown_ends_at, now)
            if redraw_at is not None:
                wake_at = min(wake_at, redraw_at)
        if self._buried:
            wake_at = min(wake_at, self._posted_at + REPOST_INTERVAL)
        try:
            await asyncio.wait_for(self._wake.wait(), max((wake_at - now).total_seconds(), 0.0))
        except TimeoutError:
            pass
        self._wake.clear()

    # --- The notices ----------------------------------------------------------

    def _add_notice(self, notice: Notice) -> None:
        if self._notice is not None and not self._notice_posted:
            # Nobody has seen the notice before this one yet: show both.
            self._notice = self._notice.and_then(notice)
        else:
            self._notice = notice
        self._notice_posted = False
        self._pings = tuple(dict.fromkeys(self._pings + notice.mention_ids))

    def _content(self) -> str | None:
        return self._notice.text if self._notice is not None else None

    # --- The card -------------------------------------------------------------

    def _must_post(self, view: SessionView, now: datetime) -> bool:
        """Whether to post the card again, rather than edit it."""
        if (
            self._panel is None
            or not self._notice_posted  # posted, not edited in, so its members are notified
            or self._content() != self._shown_content
            or CardButtons.of(view) != self._panel_buttons  # the card's buttons change
        ):
            return True
        return self._buried and now >= self._posted_at + REPOST_INTERVAL

    async def _post(self, view: SessionView, embed: discord.Embed) -> None:
        """Post the card at the bottom of the channel, mentioning whoever must be told, and delete the one before."""
        content = self._content()
        pings = self._pings
        old = self._panel
        self._panel = await send_panel(
            self._channel,
            embed,
            content=content,
            mention_ids=pings,
            buttons=CardButtons.of(view),
        )
        # A notice added while the card was being sent (the moderator clicked
        # Next, say) is not on it yet: it stays to be posted, with its mentions.
        self._pings = tuple(member_id for member_id in self._pings if member_id not in pings)
        self._notice_posted = self._content() == content
        self._panel_buttons = CardButtons.of(view)
        self._shown_content = content
        self._shown_embed = embed.to_dict()
        self._posted_at = discord.utils.utcnow()
        if old is not None:
            await _delete(old)

    async def _post_or_abort(self, view: SessionView, embed: discord.Embed) -> None:
        try:
            await self._post(view, embed)
        except (discord.Forbidden, discord.NotFound):
            # The channel is gone, or the bot may no longer post in it: nobody
            # could follow the session, so it ends. The old card, if any, is
            # kept: the summary may still replace it.
            log.warning(
                "Can't post in channel %s any more, so its session ends",
                self.channel_id,
                exc_info=True,
            )
            await self._use_cases.abort_session.execute(self.channel_id)
            self.wake()

    async def _redraw(self, view: SessionView, embed: discord.Embed) -> None:
        assert self._panel is not None
        drawn = embed.to_dict()
        if drawn == self._shown_embed:
            return
        try:
            # Only the embed changes: the members mentioned above it are not mentioned again.
            await self._panel.edit(embed=embed)
        except discord.NotFound:
            # Someone deleted the card: post it again.
            self._panel = None
            await self._post_or_abort(view, embed)
            return
        self._shown_embed = drawn

    async def _show_end(self, ended: SessionEnded | None) -> None:
        """Show the session's summary, without buttons, at the bottom of the channel."""
        embed = final_embed(ended)
        panel = self._panel
        buried = self._buried
        if panel is not None and not buried and await _turn_into_summary(panel, embed):
            return
        try:
            await self._channel.send(embed=embed)
        except discord.HTTPException:
            # Usually the channel was deleted, which is why the session ended.
            log.info("Could not post the end of the session in channel %s", self.channel_id)
            if panel is not None and buried:
                # At least take the buttons away from the card.
                await _turn_into_summary(panel, embed)
            return
        if panel is not None:
            await _delete(panel)


async def _turn_into_summary(panel: discord.Message, embed: discord.Embed) -> bool:
    """Edit the card into the session's summary. Return False if the card was deleted."""
    try:
        await panel.edit(content=None, embed=embed, view=None)
    except discord.NotFound:
        return False
    except discord.HTTPException:
        log.warning("Could not show the end of the session on message %s", panel.id, exc_info=True)
    return True


async def _delete(message: discord.Message) -> None:
    try:
        await message.delete()
    except discord.NotFound:
        pass  # Already deleted.
    except discord.HTTPException:
        log.warning("Could not delete message %s", message.id, exc_info=True)
