"""Discord UI for a session's card: what it shows, and the buttons on it.

The card is posted in the channel where /myturn was used, and kept at the
bottom of the channel (see session_runner.py). Before the session starts, it
shows the session's voice channel, its time and the queue. Once the moderator
clicks Start session, it shows the session's time counting down, whose turn
it is, and the queue. Turns are not timed: the moderator gives the turn with
Next. While the session runs the countdown is redrawn every COUNTDOWN_STEP
seconds; while the moderator has paused it, it stands still. When the session
ends the card turns into a summary.

The buttons have fixed custom IDs, and act on the session of the channel the
card is in. Everyone can click every button: the use cases refuse a
moderator's button clicked by anyone else.
"""

import math
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, cast

import discord

from bot.adapters.driving.discord.ui.messages import (
    client_of,
    format_duration,
    refuse,
    reply,
    report_failure,
)
from bot.adapters.driving.discord.ui.moderator_controls import (
    end_session,
    next_turn,
    open_extend_popup,
    open_moderator_picker,
    set_paused,
    set_queue_open,
    start_session,
)
from bot.core.domain.errors import DomainError
from bot.core.domain.turn_session import START_TIME_LIMIT, EndReason, SessionEnded
from bot.core.ports.driving.commands.turn_session import MemberRequest
from bot.core.ports.driving.queries.turn_session import SessionView

# How often the session's countdown is redrawn. Discord limits how often a bot
# can edit messages, so it cannot be redrawn every second. The times shown with
# Discord timestamps (<t:...:R>) count down by themselves in between.
COUNTDOWN_STEP = 5  # seconds
BAR_LENGTH = 10  # squares
# An embed field holds 1024 characters, about 35 mentions.
MAX_LISTED_MEMBERS = 20

TITLE = "\N{HAPPY PERSON RAISING ONE HAND} My Turn"
EMPTY_SQUARE = "\N{BLACK LARGE SQUARE}"
SESSION_SQUARE = "\N{LARGE BLUE SQUARE}"


def _minutes(duration: timedelta) -> int:
    return int(duration.total_seconds() // 60)


# --- What the card shows ------------------------------------------------------


def _left(length: timedelta, ends_at: datetime, now: datetime) -> tuple[timedelta, float]:
    """The time left, from length down to 0, and the share of length it is (1.0 at the start)."""
    left = min(max(ends_at - now, timedelta(0)), length)
    return left, (left / length if length > timedelta(0) else 0.0)


def _bar(share: float) -> str:
    filled = min(math.ceil(share * BAR_LENGTH), BAR_LENGTH)
    return SESSION_SQUARE * filled + EMPTY_SQUARE * (BAR_LENGTH - filled)


def session_countdown(session_time: timedelta, ends_at: datetime, now: datetime) -> str:
    """The session's time left at a given moment: a bar of squares, the time left, and when it ends."""
    left, share = _left(session_time, ends_at, now)
    return f"{_bar(share)}  **{format_duration(left)}** left, until {discord.utils.format_dt(ends_at, 't')}"


def paused_countdown(session_time: timedelta, ends_at: datetime, paused_at: datetime, resumes_by: datetime) -> str:
    """The session's time left while it is paused, and when it resumes by itself."""
    left, share = _left(session_time, ends_at, paused_at)
    return (
        f"{_bar(share)}  **{format_duration(left)}** left, \N{DOUBLE VERTICAL BAR} paused\n"
        f"It resumes by itself {discord.utils.format_dt(resumes_by, 'R')}, unless the moderator "
        "resumes it sooner."
    )


def whose_turn(view: SessionView) -> str:
    """Who has the turn, or what happens next if nobody has it."""
    if view.current_id is not None:
        return f"<@{view.current_id}>"
    nobody = "Nobody yet" if view.turns_taken == 0 else "Nobody"
    if view.queue:
        return f"{nobody}. The moderator gives the turn to the first member in the queue with **Next**."
    if view.queue_open:
        return f"{nobody}. Click **Join queue** to take a turn."
    return f"{nobody}, and the queue is empty and closed."


def queue_text(queue: tuple[int, ...], queue_open: bool = True) -> str:
    if not queue:
        return "Empty. Click **Join queue** to take a turn." if queue_open else "Empty, and closed."
    lines = [
        f"{place}. <@{member_id}>"
        for place, member_id in enumerate(queue[:MAX_LISTED_MEMBERS], start=1)
    ]
    if len(queue) > MAX_LISTED_MEMBERS:
        lines.append(f"…and {len(queue) - MAX_LISTED_MEMBERS} more")
    return "\n".join(lines)


def panel_embed(view: SessionView, now: datetime) -> discord.Embed:
    """The card as it looks at a given moment."""
    embed = discord.Embed(
        title=TITLE,
        description=f"**Moderator:** <@{view.moderator_id}>\n**Voice channel:** <#{view.voice_channel_id}>",
        colour=discord.Colour.blurple(),
    )
    if view.started_at is None or view.ends_at is None:
        embed.add_field(
            name="Session time",
            value=f"**{format_duration(view.session_time)}**. It starts counting down "
            "when the moderator clicks **Start session**.",
            inline=False,
        )
        embed.add_field(
            name="Waiting to start",
            value=f"Join <#{view.voice_channel_id}>, then the queue, to take a turn. The moderator "
            "starts the session when everyone is ready. If they haven't started it "
            f"{discord.utils.format_dt(view.start_by, 'R')}, it's cancelled.",
            inline=False,
        )
    else:
        if view.paused_at is not None and view.resumes_by is not None:
            # The countdown stands still at the moment the session was paused.
            embed.title = f"{TITLE} (paused)"
            embed.colour = discord.Colour.light_grey()
            countdown = paused_countdown(view.session_time, view.ends_at, view.paused_at, view.resumes_by)
        else:
            countdown = session_countdown(view.session_time, view.ends_at, now)
        embed.add_field(name="Session time left", value=countdown, inline=False)
        embed.add_field(name="Whose turn", value=whose_turn(view), inline=False)
    queue_name = f"Queue ({len(view.queue)})"
    if not view.queue_open:
        queue_name += " \N{LOCK} closed: nobody else can join"
    embed.add_field(name=queue_name, value=queue_text(view.queue, view.queue_open), inline=False)
    embed.set_footer(
        text="The moderator gives the turn to the first member in the queue with Next, one member "
        "at a time, and the bot mentions whoever is next in line. A member who isn't in the voice "
        "channel when their turn comes is skipped."
    )
    return embed


def final_embed(ended: SessionEnded | None) -> discord.Embed:
    """The summary the card turns into when the session ends. None if the bot doesn't know how."""
    match ended:
        case SessionEnded(reason=EndReason.NOT_STARTED):
            description = (
                f"The moderator didn't start the session within {_minutes(START_TIME_LIMIT)} "
                "minutes, so it was cancelled."
            )
        case SessionEnded(reason=EndReason.ENDED_BY_MODERATOR, started_at=None, moderator_id=moderator_id):
            description = f"<@{moderator_id}> cancelled the session before it started."
        case SessionEnded(reason=EndReason.TIME_UP):
            description = "\N{STOPWATCH} Time's up! Thanks, everyone."
        case SessionEnded(reason=EndReason.ENDED_BY_MODERATOR, moderator_id=moderator_id):
            description = f"<@{moderator_id}> ended the session."
        case _:
            description = "The session has ended."
    embed = discord.Embed(
        title=f"{TITLE} has ended",
        description=description + "\nUse `/myturn` to start a new one.",
        colour=discord.Colour.dark_grey(),
    )
    if ended is not None and ended.started_at is not None:
        embed.add_field(name="Turns taken", value=str(ended.turns_taken))
        embed.add_field(name="Lasted", value=format_duration(ended.ended_at - ended.started_at))
    return embed


def next_redraw(countdown_ends_at: datetime, now: datetime) -> datetime | None:
    """When to redraw a countdown that ends at countdown_ends_at next, or None if it ends first.

    The redraws fall on whole steps before the end (29:55, 29:50, ...), so the
    countdown shows round numbers.
    """
    left = (countdown_ends_at - now).total_seconds()
    steps_left = math.ceil(left / COUNTDOWN_STEP) - 1
    if steps_left <= 0:
        return None
    return countdown_ends_at - timedelta(seconds=steps_left * COUNTDOWN_STEP)


async def send_panel(
    channel: discord.abc.Messageable,
    embed: discord.Embed,
    *,
    content: str | None,
    mention_ids: tuple[int, ...],
    buttons: "CardButtons",
) -> discord.Message:
    """Post the card, with a line of text above it that mentions only the members in mention_ids."""
    mentions = (
        discord.AllowedMentions(users=[discord.Object(member_id) for member_id in mention_ids])
        if mention_ids
        else discord.AllowedMentions.none()
    )
    panel_view = SessionPanelView(buttons)
    message = await channel.send(content=content, embed=embed, view=panel_view, allowed_mentions=mentions)
    # The SessionPanelView registered in setup_hook handles clicks on every
    # card, including cards posted before a restart. Stop this copy so
    # discord.py does not keep a view in memory for every card ever posted.
    panel_view.stop()
    return message


# --- The buttons --------------------------------------------------------------


@dataclass(frozen=True)
class CardButtons:
    """What decides which buttons a card has."""

    started: bool = False
    queue_open: bool = True
    paused: bool = False

    @classmethod
    def of(cls, view: SessionView) -> "CardButtons":
        return cls(started=view.started, queue_open=view.queue_open, paused=view.paused_at is not None)


class SessionPanelView(discord.ui.View):
    """The card's buttons.

    The first row is the queue's: Join queue, Leave queue, and Close queue, or
    Reopen queue with Join queue greyed out once it is closed. The second is
    the moderator's: Start session, then Next and Pause or Resume once the
    session has started; Add time, Transfer moderator and End session.

    Without buttons, the view has every button, in as many rows as they need:
    the copy registered in setup_hook needs them all, to handle clicks on any
    card.
    """

    def __init__(self, buttons: CardButtons | None = None) -> None:
        super().__init__(timeout=None)
        if buttons is None:
            return
        if buttons.started:
            session_buttons = [self.next, self.resume if buttons.paused else self.pause]
        else:
            session_buttons = [self.start]
        rows = [
            [self.join, self.leave, self.close_queue if buttons.queue_open else self.reopen_queue],
            [*session_buttons, self.extend, self.transfer, self.end],
        ]
        self.clear_items()
        for row, items in enumerate(rows):
            for item in items:
                item.row = row
                self.add_item(item)
        self.join.disabled = not buttons.queue_open

    # Discord shows each button's emoji before its label.
    @discord.ui.button(
        label="Join queue",
        emoji="\N{RAISED HAND}",
        style=discord.ButtonStyle.success,
        custom_id="myturn:join",
    )
    async def join(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        client = client_of(interaction)
        request = _member_request(interaction)
        try:
            position = await client.use_cases.join_queue.execute(request)
        except DomainError as error:
            await refuse(interaction, error)
            return
        client.wake_session(request.channel_id)
        await reply(
            interaction,
            f"You're number {position} in the queue. I'll mention you here when you're next, "
            "and when the moderator gives you the turn.",
        )

    @discord.ui.button(label="Leave queue", emoji="\N{DOOR}", custom_id="myturn:leave")
    async def leave(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        client = client_of(interaction)
        request = _member_request(interaction)
        try:
            await client.use_cases.leave_queue.execute(request)
        except DomainError as error:
            await refuse(interaction, error)
            return
        client.wake_session(request.channel_id)
        await reply(interaction, "You've left the queue.")

    @discord.ui.button(label="Close queue", emoji="\N{LOCK}", custom_id="myturn:close")
    async def close_queue(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        await set_queue_open(interaction, queue_open=False)

    @discord.ui.button(label="Reopen queue", emoji="\N{OPEN LOCK}", custom_id="myturn:reopen")
    async def reopen_queue(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        await set_queue_open(interaction, queue_open=True)

    @discord.ui.button(
        label="Start session",
        emoji="\N{BLACK RIGHT-POINTING TRIANGLE}",
        style=discord.ButtonStyle.primary,
        custom_id="myturn:start",
    )
    async def start(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        await start_session(interaction)

    @discord.ui.button(
        label="Next",
        emoji="\N{BLACK RIGHT-POINTING DOUBLE TRIANGLE WITH VERTICAL BAR}",
        style=discord.ButtonStyle.primary,
        custom_id="myturn:next",
    )
    async def next(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        """The moderator gives the turn to the first member in the queue."""
        await next_turn(interaction)

    @discord.ui.button(label="Pause", emoji="\N{DOUBLE VERTICAL BAR}", custom_id="myturn:pause")
    async def pause(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        await set_paused(interaction, paused=True)

    @discord.ui.button(
        label="Resume",
        emoji="\N{BLACK RIGHT-POINTING TRIANGLE}",
        style=discord.ButtonStyle.primary,
        custom_id="myturn:resume",
    )
    async def resume(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        await set_paused(interaction, paused=False)

    @discord.ui.button(label="Add time", emoji="\N{STOPWATCH}", custom_id="myturn:extend")
    async def extend(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        await open_extend_popup(interaction)

    @discord.ui.button(label="Transfer moderator", emoji="\N{CROWN}", custom_id="myturn:transfer")
    async def transfer(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        await open_moderator_picker(interaction)

    @discord.ui.button(
        label="End session",
        emoji="\N{OCTAGONAL SIGN}",
        style=discord.ButtonStyle.danger,
        custom_id="myturn:end",
    )
    async def end(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        await end_session(interaction)

    async def on_error(
        self, interaction: discord.Interaction, error: Exception, item: discord.ui.Item[Any], /
    ) -> None:
        await report_failure(interaction, error)


def _member_request(interaction: discord.Interaction) -> MemberRequest:
    return MemberRequest(channel_id=cast(int, interaction.channel_id), actor_id=interaction.user.id)
