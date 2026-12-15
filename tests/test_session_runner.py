"""The Discord side of a running session: the card, its notices, keeping it at the bottom, and the summary.

The runner is driven one step at a time here, with a fake channel, instead of
waiting for its timers. Times are in seconds after T0, when the session is
opened; the moderator starts it at 40 (see test_timeline.py).
"""

import asyncio
import itertools
from types import SimpleNamespace

import discord
import pytest

from bot.adapters.driving.discord.session_runner import SessionRunner
from bot.adapters.driving.discord.ui.notices import (
    Notice,
    new_moderator_notice,
    paused_notice,
    queue_notice,
    resumed_notice,
    turn_passed_notice,
)
from bot.core.domain.turn_session import EndReason
from bot.core.ports.driving.commands.moderator_controls import (
    ModeratorRequest,
    SetPausedRequest,
    SetQueueOpenRequest,
)
from tests.fakes import CHANNEL_ID, MEMBER_A, MEMBER_B, MEMBER_C, MODERATOR_ID, begin, join, open_session

_ids = itertools.count(1)  # Discord's IDs grow with time


def http_error(error_class, status):
    return error_class(SimpleNamespace(status=status, reason="refused"), "refused")


class FakeMessage:
    def __init__(self, content, embed, view):
        self.id = next(_ids)
        self.content = content
        self.embed = embed
        self.view = view
        self.edits = 0
        self.deleted = False

    async def edit(self, **changes):
        if self.deleted:
            raise http_error(discord.NotFound, 404)
        self.edits += 1
        for name, value in changes.items():
            setattr(self, name, value)

    async def delete(self):
        self.deleted = True


class FakeChannel:
    def __init__(self):
        self.sent: list[FakeMessage] = []
        self.send_error: Exception | None = None
        self.during_send = lambda: None  # lets a test act while a message is being sent

    async def send(self, content=None, *, embed=None, view=None, allowed_mentions=None):
        self.during_send()
        if self.send_error is not None:
            raise self.send_error
        message = FakeMessage(content, embed, view)
        message.allowed_mentions = allowed_mentions
        self.sent.append(message)
        return message

    @property
    def shown(self) -> list[FakeMessage]:
        return [message for message in self.sent if not message.deleted]


def someone_posts(runner):
    """Another member posts a message in the channel."""
    runner.message_posted(next(_ids))


def mentioned(message):
    users = message.allowed_mentions.users
    return [] if users is False else [user.id for user in users]


def buttons(message):
    return [item.custom_id for item in message.view.children]


@pytest.fixture
def run(clock, monkeypatch):
    """Run a coroutine with Discord's clock showing the fake clock's time."""
    monkeypatch.setattr(discord.utils, "utcnow", lambda: clock.time)
    loop = asyncio.new_event_loop()
    yield loop.run_until_complete
    loop.close()


@pytest.fixture
def channel():
    return FakeChannel()


@pytest.fixture
def runner(use_cases, channel, clock, run):
    """A runner for a session just opened at 0, with its card posted."""
    open_session(use_cases)
    done = []
    session_runner = SessionRunner(
        use_cases=use_cases, channel_id=CHANNEL_ID, channel=channel, on_done=done.append
    )
    session_runner.done = done
    view = run(use_cases.get_session.execute(CHANNEL_ID))
    run(session_runner.post_card(view))
    return session_runner


def step(runner, clock, run, seconds):
    clock.set(seconds)
    return run(runner._step())


def click_next(runner, use_cases, clock, run, seconds):
    """The moderator clicks Next at this many seconds after T0, as the card's button does."""
    clock.set(seconds)
    passed = run(use_cases.next_turn.execute(ModeratorRequest(CHANNEL_ID, MODERATOR_ID)))
    runner.notify(turn_passed_notice(passed))
    return passed


@pytest.fixture
def started(runner, use_cases, clock, run):
    """The runner's session, started at 40 with MEMBER_A and MEMBER_B in the queue, and the card brought up to date."""
    join(use_cases, MEMBER_A)
    join(use_cases, MEMBER_B)
    begin(use_cases, clock, 40)
    step(runner, clock, run, 40)
    return runner


# --- The card -----------------------------------------------------------------


def test_the_card_is_posted_without_mentioning_anyone_and_with_a_start_button(runner, channel):
    [card] = channel.sent
    assert card.content is None
    assert card.embed.title == "🙋 My Turn"
    assert card.embed.fields[0].name == "Session time"
    assert mentioned(card) == []
    assert "myturn:start" in buttons(card) and "myturn:next" not in buttons(card)


def test_a_change_redraws_the_card_once(runner, channel, use_cases, clock, run):
    [card] = channel.sent
    join(use_cases, MEMBER_A)
    step(runner, clock, run, 5)
    assert card.edits == 1
    assert card.embed.fields[2].value == f"1. <@{MEMBER_A}>"
    step(runner, clock, run, 5)
    assert card.edits == 1  # nothing changed, so no edit
    assert channel.shown == [card]


def test_starting_posts_the_card_again_with_the_countdown_and_tells_the_first_member_they_are_next(
    started, channel
):
    first_card, card = channel.sent
    assert first_card.deleted
    assert card.content == f"⏰ <@{MEMBER_A}>, you're next! Get ready."
    assert mentioned(card) == [MEMBER_A]
    assert "myturn:start" not in buttons(card)
    assert "myturn:next" in buttons(card)
    assert card.embed.fields[0].name == "Session time left"
    assert "**30:00** left" in card.embed.fields[0].value
    assert card.embed.fields[1].value.startswith("Nobody yet. The moderator gives the turn")


def test_next_posts_the_card_again_mentioning_whose_turn_it_is_and_who_is_next(
    started, channel, use_cases, clock, run
):
    old_card = channel.sent[-1]
    click_next(started, use_cases, clock, run, 50)
    step(started, clock, run, 50)
    assert old_card.deleted
    [card] = channel.shown
    assert card.content == f"🙋 <@{MEMBER_A}>, it's your turn!\n⏰ <@{MEMBER_B}>, you're next! Get ready."
    assert mentioned(card) == [MEMBER_A, MEMBER_B]
    assert card.embed.fields[1].name == "Whose turn"
    assert card.embed.fields[1].value == f"<@{MEMBER_A}>"
    assert card.embed.fields[2].value == f"1. <@{MEMBER_B}>"


def test_the_countdown_is_redrawn_but_the_turn_never_changes_by_itself(started, channel, use_cases, clock, run):
    click_next(started, use_cases, clock, run, 50)
    step(started, clock, run, 50)
    [card] = channel.shown
    step(started, clock, run, 55)  # the countdown is redrawn, without a new mention
    assert channel.shown == [card]
    assert "**29:45** left" in card.embed.fields[0].value  # 1840 - 55 seconds
    step(started, clock, run, 1000)
    assert channel.shown == [card]
    assert card.embed.fields[1].value == f"<@{MEMBER_A}>"


def test_next_with_nobody_left_in_the_queue_ends_the_turn_without_mentioning_anyone(
    started, channel, use_cases, clock, run
):
    click_next(started, use_cases, clock, run, 50)  # A
    click_next(started, use_cases, clock, run, 60)  # B
    step(started, clock, run, 60)
    click_next(started, use_cases, clock, run, 70)  # nobody
    step(started, clock, run, 70)
    card = channel.sent[-1]
    assert card.content == (
        f"✅ <@{MEMBER_B}>'s turn is over.\n⏳ Nobody is in the queue. Click **Join queue** to take a turn."
    )
    assert mentioned(card) == []
    assert card.embed.fields[1].value == "Nobody. Click **Join queue** to take a turn."


def test_a_member_skipped_for_not_being_there_is_shown_with_the_next_turn(
    started, channel, use_cases, clock, run, voice
):
    voice.leave(MEMBER_A)
    click_next(started, use_cases, clock, run, 50)
    step(started, clock, run, 50)
    card = channel.sent[-1]
    assert card.content == (
        f"⏭ <@{MEMBER_A}> isn't in the voice channel, so their turn was skipped.\n"
        f"🙋 <@{MEMBER_B}>, it's your turn!"
    )
    assert mentioned(card) == [MEMBER_B]


def test_a_member_who_joins_an_empty_queue_is_told_they_are_next(started, channel, use_cases, clock, run):
    click_next(started, use_cases, clock, run, 50)  # A
    click_next(started, use_cases, clock, run, 60)  # B
    step(started, clock, run, 60)
    join(use_cases, MEMBER_C)
    step(started, clock, run, 65)
    card = channel.sent[-1]
    assert card.content == f"⏰ <@{MEMBER_C}>, you're next! Get ready."
    assert mentioned(card) == [MEMBER_C]


def test_a_deleted_card_is_posted_again(runner, channel, use_cases, clock, run):
    [card] = channel.sent
    run(card.delete())
    join(use_cases, MEMBER_A)
    step(runner, clock, run, 5)
    [new_card] = channel.shown
    assert new_card is not card and new_card.content is None


# --- Keeping the card at the bottom of the channel ----------------------------


def test_a_message_from_someone_else_moves_the_card_below_it_at_most_every_2_seconds(
    started, channel, clock, run
):
    [card] = channel.shown  # posted at 40
    someone_posts(started)
    assert started._wake.is_set()  # the runner acts at once
    step(started, clock, run, 41)
    assert channel.shown == [card]  # too soon after the last post
    step(started, clock, run, 42)
    [new_card] = channel.shown
    assert new_card is not card
    # The notice stays, but its member is not mentioned again.
    assert new_card.content == card.content
    assert mentioned(new_card) == []


def test_the_card_stays_where_it_is_while_nobody_else_posts(started, channel, clock, run):
    [card] = channel.shown
    for seconds in (45, 50, 55):
        step(started, clock, run, seconds)
    assert channel.shown == [card]


def test_a_notice_moves_the_card_down_at_once_to_mention_its_member(runner, channel, clock, run):
    runner.notify(new_moderator_notice(MEMBER_A, MODERATOR_ID))
    step(runner, clock, run, 1)  # even within 2 seconds of the last post
    first_card, card = channel.sent
    assert first_card.deleted
    assert f"<@{MEMBER_A}> is now the moderator" in card.content
    assert mentioned(card) == [MEMBER_A]


def test_a_notice_that_arrives_while_the_card_is_being_sent_is_posted_next(started, channel, clock, run):
    def moderator_acts_meanwhile():
        channel.during_send = lambda: None
        started.notify(Notice(text="two", mention_ids=(MEMBER_B,)))

    started.notify(Notice(text="one", mention_ids=(MEMBER_A,)))
    channel.during_send = moderator_acts_meanwhile
    step(started, clock, run, 41)
    first = channel.sent[-1]
    assert (first.content, mentioned(first)) == ("one", [MEMBER_A])
    step(started, clock, run, 41)
    second = channel.sent[-1]
    assert (second.content, mentioned(second)) == ("one\ntwo", [MEMBER_B])  # A isn't mentioned twice


def test_closing_the_queue_posts_the_card_again_with_reopen_queue(started, channel, use_cases, clock, run):
    old_card = channel.sent[-1]
    run(use_cases.set_queue_open.execute(SetQueueOpenRequest(CHANNEL_ID, MODERATOR_ID, False)))
    started.notify(queue_notice(False))
    step(started, clock, run, 41)
    card = channel.sent[-1]
    assert old_card.deleted
    assert card.content == "🔒 The moderator closed the queue: nobody else can join it."
    assert mentioned(card) == []
    assert "myturn:reopen" in buttons(card) and "myturn:close" not in buttons(card)


def test_a_paused_session_shows_resume_and_stops_redrawing(started, channel, use_cases, clock, run):
    clock.set(100)
    run(use_cases.set_paused.execute(SetPausedRequest(CHANNEL_ID, MODERATOR_ID, True)))
    started.notify(paused_notice())
    step(started, clock, run, 100)
    card = channel.sent[-1]
    assert card.embed.title == "🙋 My Turn (paused)"
    assert card.content == "⏸ The moderator paused the session: its countdown has stopped."
    assert "myturn:resume" in buttons(card) and "myturn:pause" not in buttons(card)
    assert "myturn:next" in buttons(card)  # the moderator can still give the turn
    assert started._countdown_ends_at is None  # no redraws while the countdown stands still
    step(started, clock, run, 500)
    assert card.edits == 0 and channel.shown == [card]

    clock.set(600)
    run(use_cases.set_paused.execute(SetPausedRequest(CHANNEL_ID, MODERATOR_ID, False)))
    started.notify(resumed_notice(timed_out=False))
    step(started, clock, run, 600)
    card = channel.sent[-1]
    assert card.content == "▶ The moderator resumed the session."
    assert mentioned(card) == []
    assert "**29:00** left" in card.embed.fields[0].value  # as at the pause, 60 seconds after the start


def test_a_pause_that_times_out_resumes_and_says_so(started, channel, use_cases, clock, run):
    clock.set(100)
    run(use_cases.set_paused.execute(SetPausedRequest(CHANNEL_ID, MODERATOR_ID, True)))
    step(started, clock, run, 100 + 30 * 60)
    card = channel.sent[-1]
    assert card.content.startswith("▶ The pause has lasted its longest, so the session has resumed.")
    assert "myturn:pause" in buttons(card)


def test_a_failed_post_keeps_the_mentions_for_the_next_try(runner, channel, use_cases, clock, run):
    join(use_cases, MEMBER_A)
    begin(use_cases, clock, 40)
    channel.send_error = http_error(discord.HTTPException, 500)
    with pytest.raises(discord.HTTPException):
        step(runner, clock, run, 40)  # the runner logs it, and tries again
    channel.send_error = None
    step(runner, clock, run, 45)
    card = channel.sent[-1]
    assert card.content == f"⏰ <@{MEMBER_A}>, you're next! Get ready."
    assert mentioned(card) == [MEMBER_A]


# --- The end ------------------------------------------------------------------


def test_the_card_turns_into_the_summary_when_the_moderator_ends_the_session(
    started, channel, use_cases, clock, run
):
    card = channel.sent[-1]
    clock.set(50)
    run(use_cases.end_session.execute(ModeratorRequest(CHANNEL_ID, MODERATOR_ID)))
    assert step(started, clock, run, 51) is True
    assert card.view is None and card.content is None
    assert card.embed.title == "🙋 My Turn has ended"
    assert f"<@{MODERATOR_ID}> ended the session." in card.embed.description


def test_the_summary_is_posted_at_the_bottom_if_the_card_is_not(started, channel, use_cases, clock, run):
    card = channel.sent[-1]
    someone_posts(started)
    clock.set(41)
    run(use_cases.end_session.execute(ModeratorRequest(CHANNEL_ID, MODERATOR_ID)))
    assert step(started, clock, run, 41) is True
    assert card.deleted
    [summary] = channel.shown
    assert summary.embed.title == "🙋 My Turn has ended"
    assert summary.view is None


def test_the_session_ends_when_its_time_is_up(started, channel, use_cases, clock, run):
    click_next(started, use_cases, clock, run, 50)
    step(started, clock, run, 50)
    card = channel.sent[-1]
    assert step(started, clock, run, 40 + 30 * 60) is True
    assert "Time's up!" in card.embed.description
    assert [(field.name, field.value) for field in card.embed.fields] == [("Turns taken", "1"), ("Lasted", "30:00")]


def test_a_session_cancelled_before_it_starts_says_so(runner, channel, use_cases, clock, run):
    [card] = channel.sent
    run(use_cases.end_session.execute(ModeratorRequest(CHANNEL_ID, MODERATOR_ID)))
    assert step(runner, clock, run, 30) is True
    assert f"<@{MODERATOR_ID}> cancelled the session before it started." in card.embed.description


def test_a_session_not_started_within_15_minutes_is_cancelled(runner, channel, clock, run):
    [card] = channel.sent
    assert step(runner, clock, run, 15 * 60 - 1) is False
    assert step(runner, clock, run, 15 * 60) is True
    assert "didn't start the session within 15 minutes" in card.embed.description


def test_a_session_the_bot_can_no_longer_post_in_is_aborted(runner, channel, use_cases, clock, run, history):
    [card] = channel.sent
    join(use_cases, MEMBER_A)
    begin(use_cases, clock, 40)
    channel.send_error = http_error(discord.Forbidden, 403)
    assert step(runner, clock, run, 40) is False  # mentioning the first member fails: the session is aborted
    assert step(runner, clock, run, 40) is True
    assert run(use_cases.get_session.execute(CHANNEL_ID)) is None
    assert list(history.ended.values()) == [EndReason.INTERRUPTED]
    # The old card shows the end, so nobody keeps clicking its buttons.
    assert card.view is None and card.embed.title == "🙋 My Turn has ended"


def test_the_runner_stops_and_says_so_once_the_session_has_ended(runner, use_cases, clock, run):
    run(use_cases.end_session.execute(ModeratorRequest(CHANNEL_ID, MODERATOR_ID)))

    async def run_to_the_end():
        runner.start()
        await asyncio.wait_for(runner._task, timeout=5)

    run(run_to_the_end())
    assert runner.done == [runner]
