"""What the session's card, its buttons and its notices look like."""

import asyncio
from datetime import timedelta

import discord
import pytest

from bot.adapters.driving.discord.ui.messages import format_duration
from bot.adapters.driving.discord.ui.notices import (
    Notice,
    heads_up_notice,
    new_moderator_notice,
    paused_notice,
    queue_notice,
    resumed_notice,
    turn_passed_notice,
)
from bot.adapters.driving.discord.ui.session_panel import (
    CardButtons,
    SessionPanelView,
    final_embed,
    next_redraw,
    panel_embed,
    queue_text,
    session_countdown,
)
from bot.core.domain.turn_session import EndReason, MemberWarned, SessionEnded, TurnPassed
from bot.core.ports.driving.queries.turn_session import SessionView
from tests.fakes import CHANNEL_ID, MEMBER_A, MEMBER_B, MEMBER_C, MODERATOR_ID, VOICE_ID, at

BLUE, EMPTY = "🟦", "⬛"


def view(*, current_id=None, queue=(), turns_taken=0, started=True, queue_open=True, paused_at=None) -> SessionView:
    """The card's view of a 30-minute session opened at 0, and started at 40 unless started is False."""
    return SessionView(
        channel_id=CHANNEL_ID,
        moderator_id=MODERATOR_ID,
        voice_channel_id=VOICE_ID,
        session_time=timedelta(minutes=30),
        start_by=at(15 * 60),
        started_at=at(40) if started else None,
        ends_at=at(40 + 30 * 60) if started else None,
        current_id=current_id,
        queue=queue,
        queue_open=queue_open,
        paused_at=paused_at,
        resumes_by=paused_at + timedelta(minutes=30) if paused_at is not None else None,
        turns_taken=turns_taken,
    )


@pytest.mark.parametrize(
    ("duration", "text"),
    [
        (timedelta(0), "0:00"),
        (timedelta(seconds=4.2), "0:05"),
        (timedelta(minutes=3), "3:00"),
        (timedelta(minutes=1, seconds=30), "1:30"),
        (timedelta(hours=1, minutes=5, seconds=9), "1:05:09"),
        (timedelta(seconds=-3), "0:00"),
    ],
)
def test_durations_show_as_minutes_and_seconds(duration, text):
    assert format_duration(duration) == text


def test_the_sessions_countdown_shrinks_in_blue_and_says_when_it_ends():
    ends = at(40 + 30 * 60)
    assert session_countdown(timedelta(minutes=30), ends, at(40)) == (
        f"{BLUE * 10}  **30:00** left, until <t:{int(ends.timestamp())}:t>"
    )
    assert session_countdown(timedelta(minutes=30), ends, ends - timedelta(minutes=7, seconds=30)).startswith(
        f"{BLUE * 3 + EMPTY * 7}  **7:30** left"
    )
    assert session_countdown(timedelta(minutes=30), ends, ends + timedelta(seconds=3)).startswith(
        f"{EMPTY * 10}  **0:00** left"
    )


def test_before_the_start_the_card_shows_the_sessions_time_and_when_it_is_cancelled():
    embed = panel_embed(view(started=False, queue=(MEMBER_A,)), at(10))
    session_time, waiting, queue = embed.fields
    assert session_time.name == "Session time"
    assert session_time.value.startswith("**30:00**. It starts counting down when the moderator clicks")
    assert waiting.name == "Waiting to start"
    assert waiting.value.startswith(f"Join <#{VOICE_ID}>, then the queue, to take a turn.")
    assert f"<t:{int(at(15 * 60).timestamp())}:R>, it's cancelled." in waiting.value
    assert queue.value == f"1. <@{MEMBER_A}>"
    assert embed.colour == discord.Colour.blurple()


def test_the_card_shows_the_sessions_time_left_whose_turn_it_is_and_no_timer_for_them():
    embed = panel_embed(view(current_id=MEMBER_A, queue=(MEMBER_B,), turns_taken=1), at(150))
    session_time, whose_turn, queue = embed.fields
    assert session_time.name == "Session time left"
    assert session_time.value.startswith(f"{BLUE * 10}  **28:10** left")
    assert (whose_turn.name, whose_turn.value) == ("Whose turn", f"<@{MEMBER_A}>")
    assert queue.name == "Queue (1)"
    assert queue.value == f"1. <@{MEMBER_B}>"
    assert embed.colour == discord.Colour.blurple()
    assert embed.description == f"**Moderator:** <@{MODERATOR_ID}>\n**Voice channel:** <#{VOICE_ID}>"


@pytest.mark.parametrize(
    ("turns_taken", "queue", "queue_open", "says"),
    [
        (0, (MEMBER_A,), True, "Nobody yet. The moderator gives the turn to the first member in the queue with **Next**."),
        (2, (MEMBER_A,), False, "Nobody. The moderator gives the turn to the first member in the queue with **Next**."),
        (2, (), True, "Nobody. Click **Join queue** to take a turn."),
        (2, (), False, "Nobody, and the queue is empty and closed."),
    ],
)
def test_when_nobody_has_the_turn_the_card_says_what_happens_next(turns_taken, queue, queue_open, says):
    [_, whose_turn, _] = panel_embed(view(turns_taken=turns_taken, queue=queue, queue_open=queue_open), at(45)).fields
    assert whose_turn.value == says


def test_a_paused_card_stands_still_and_says_when_it_resumes_by_itself():
    paused = view(current_id=MEMBER_A, turns_taken=1, paused_at=at(150))
    embed = panel_embed(paused, at(400))  # long after the pause: nothing has moved
    assert embed.title == "🙋 My Turn (paused)"
    assert embed.colour == discord.Colour.light_grey()
    session_time, whose_turn, _ = embed.fields
    assert session_time.value.startswith(f"{BLUE * 10}  **28:10** left, ⏸ paused\nIt resumes by itself <t:")
    assert whose_turn.value == f"<@{MEMBER_A}>"


def _custom_ids(panel_view):
    return [item.custom_id for item in panel_view.children]


def _rows(panel_view):
    rows: dict[int, list] = {}
    for item in panel_view.children:
        rows.setdefault(item.row, []).append(item)
    return [[item.custom_id for item in rows[row]] for row in sorted(rows)]


def test_the_card_has_start_session_before_the_start_and_next_after():
    async def build():
        return (
            SessionPanelView(CardButtons(started=False)),
            SessionPanelView(CardButtons(started=True)),
            SessionPanelView(),
        )

    waiting, started, registered = asyncio.run(build())
    assert _rows(waiting) == [
        ["myturn:join", "myturn:leave", "myturn:close"],
        ["myturn:start", "myturn:extend", "myturn:transfer", "myturn:end"],
    ]
    assert _rows(started) == [
        ["myturn:join", "myturn:leave", "myturn:close"],
        ["myturn:next", "myturn:pause", "myturn:extend", "myturn:transfer", "myturn:end"],
    ]
    # The view registered for clicks on any card has every button.
    assert set(_custom_ids(registered)) == {
        *_custom_ids(waiting),
        *_custom_ids(started),
        "myturn:reopen",
        "myturn:resume",
    }
    assert registered.is_persistent()


def test_a_paused_card_has_resume_in_place_of_pause_and_keeps_next():
    async def build():
        return SessionPanelView(CardButtons(started=True, paused=True))

    ids = _custom_ids(asyncio.run(build()))
    assert "myturn:resume" in ids and "myturn:pause" not in ids
    assert "myturn:next" in ids


def test_a_closed_queue_shows_on_the_card_with_reopen_queue_and_join_queue_greyed_out():
    async def build():
        return SessionPanelView(CardButtons(started=True, queue_open=False))

    buttons = asyncio.run(build())
    assert "myturn:reopen" in _custom_ids(buttons) and "myturn:close" not in _custom_ids(buttons)
    assert [item.disabled for item in buttons.children if item.custom_id == "myturn:join"] == [True]
    [*_, queue] = panel_embed(view(queue=(MEMBER_A,), queue_open=False), at(45)).fields
    assert queue.name == "Queue (1) 🔒 closed: nobody else can join"
    assert queue.value == f"1. <@{MEMBER_A}>"
    [*_, empty] = panel_embed(view(queue_open=False), at(45)).fields
    assert empty.value == "Empty, and closed."


def test_a_long_queue_is_cut_short():
    text = queue_text(tuple(range(1, 26)))
    assert text.splitlines()[-2:] == ["20. <@20>", "…and 5 more"]


# --- The notices --------------------------------------------------------------


def test_the_member_next_in_line_is_told_and_mentioned():
    assert heads_up_notice(MemberWarned(MEMBER_B)) == Notice(
        text=f"⏰ <@{MEMBER_B}>, you're next! Get ready.", mention_ids=(MEMBER_B,)
    )


def test_next_mentions_only_the_member_whose_turn_it_is():
    assert turn_passed_notice(TurnPassed(previous_id=MEMBER_A, member_id=MEMBER_B)) == Notice(
        text=f"🙋 <@{MEMBER_B}>, it's your turn!", mention_ids=(MEMBER_B,)
    )
    skipped = turn_passed_notice(TurnPassed(previous_id=None, member_id=MEMBER_C, skipped=(MEMBER_A, MEMBER_B)))
    assert skipped.text.splitlines() == [
        f"⏭ <@{MEMBER_A}> isn't in the voice channel, so their turn was skipped.",
        f"⏭ <@{MEMBER_B}> isn't in the voice channel, so their turn was skipped.",
        f"🙋 <@{MEMBER_C}>, it's your turn!",
    ]
    assert skipped.mention_ids == (MEMBER_C,)


def test_next_with_nobody_in_the_queue_says_so_without_mentioning_anyone():
    assert turn_passed_notice(TurnPassed(previous_id=MEMBER_A, member_id=None)) == Notice(
        text=f"✅ <@{MEMBER_A}>'s turn is over.\n⏳ Nobody is in the queue. Click **Join queue** to take a turn.",
        mention_ids=(),
    )
    only_skipped = turn_passed_notice(TurnPassed(previous_id=None, member_id=None, skipped=(MEMBER_B,)))
    assert only_skipped.text.splitlines() == [
        f"⏭ <@{MEMBER_B}> isn't in the voice channel, so their turn was skipped.",
        "⏳ Nobody is in the queue. Click **Join queue** to take a turn.",
    ]
    assert only_skipped.mention_ids == ()


def test_a_new_moderator_is_mentioned_but_not_the_one_who_handed_over():
    handed_over = new_moderator_notice(MEMBER_A, MODERATOR_ID)
    assert f"<@{MEMBER_A}> is now the moderator" in handed_over.text
    assert f"taking over from <@{MODERATOR_ID}>" in handed_over.text
    assert handed_over.mention_ids == (MEMBER_A,)


def test_closing_and_reopening_the_queue_is_shown_without_mentioning_anyone():
    assert queue_notice(False) == Notice(
        text="🔒 The moderator closed the queue: nobody else can join it.", mention_ids=()
    )
    assert queue_notice(True).text.startswith("🔓 The moderator reopened the queue")


def test_pausing_and_resuming_is_shown_without_mentioning_anyone():
    assert paused_notice() == Notice(
        text="⏸ The moderator paused the session: its countdown has stopped.", mention_ids=()
    )
    assert resumed_notice(timed_out=False) == Notice(text="▶ The moderator resumed the session.", mention_ids=())
    assert resumed_notice(timed_out=True) == Notice(
        text="▶ The pause has lasted its longest, so the session has resumed.", mention_ids=()
    )


def test_two_notices_at_once_show_and_mention_both():
    first = Notice(text="one", mention_ids=(MEMBER_A,))
    assert first.and_then(Notice(text="two", mention_ids=(MEMBER_B,))) == Notice(
        text="one\ntwo", mention_ids=(MEMBER_A, MEMBER_B)
    )


# --- The summary --------------------------------------------------------------


@pytest.mark.parametrize(
    ("reason", "says"),
    [
        (EndReason.TIME_UP, "Time's up!"),
        (EndReason.ENDED_BY_MODERATOR, f"<@{MODERATOR_ID}> ended the session."),
        (EndReason.INTERRUPTED, "The session has ended."),
    ],
)
def test_the_summary_says_why_the_session_ended(reason, says):
    ended = SessionEnded(
        reason=reason, moderator_id=MODERATOR_ID, turns_taken=4, started_at=at(40), ended_at=at(794)
    )
    embed = final_embed(ended)
    assert says in (embed.description or "")
    assert "/myturn" in (embed.description or "")
    assert [(field.name, field.value) for field in embed.fields] == [("Turns taken", "4"), ("Lasted", "12:34")]


@pytest.mark.parametrize(
    ("reason", "says"),
    [
        (EndReason.NOT_STARTED, "The moderator didn't start the session within 15 minutes"),
        (EndReason.ENDED_BY_MODERATOR, f"<@{MODERATOR_ID}> cancelled the session before it started."),
        (EndReason.INTERRUPTED, "The session has ended."),
    ],
)
def test_the_summary_of_a_session_that_never_started_has_no_details(reason, says):
    ended = SessionEnded(reason=reason, moderator_id=MODERATOR_ID, turns_taken=0, started_at=None, ended_at=at(900))
    embed = final_embed(ended)
    assert (embed.description or "").startswith(says)
    assert embed.fields == []


def test_a_summary_without_details_still_says_it_ended():
    embed = final_embed(None)
    assert (embed.description or "").startswith("The session has ended.")
    assert embed.fields == []


@pytest.mark.parametrize(
    ("seconds_left", "redraw_left"),
    [(180, 175), (177.5, 175), (175.01, 175), (175, 170), (6, 5), (5, None), (2, None)],
)
def test_the_countdown_is_redrawn_on_whole_steps_before_the_end(seconds_left, redraw_left):
    ends = at(1000)
    redraw = next_redraw(ends, ends - timedelta(seconds=seconds_left))
    expected = None if redraw_left is None else ends - timedelta(seconds=redraw_left)
    assert redraw == expected
