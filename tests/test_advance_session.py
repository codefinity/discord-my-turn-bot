"""The AdvanceSession use case, as the Discord client runs it: cancelling, telling who is next, ending.

Times are in seconds after T0, when the session is opened. The moderator
starts it at 40 (see test_timeline.py).
"""

import asyncio

from bot.core.domain.turn_session import EndReason, MemberWarned, PauseTimedOut
from bot.core.ports.driving.commands.housekeeping import SessionProgress
from bot.core.ports.driving.commands.moderator_controls import SetPausedRequest
from tests.fakes import (
    CHANNEL_ID,
    MEMBER_A,
    MEMBER_B,
    MODERATOR_ID,
    OTHER_CHANNEL_ID,
    SESSION_ID,
    advance,
    at,
    begin,
    join,
    next_turn,
    open_session,
    start,
)

END = 40 + 30 * 60


def test_a_whole_session_from_opening_to_its_end(use_cases, clock, sessions, history):
    open_session(use_cases)
    progress = advance(use_cases, clock, 0)
    assert progress == SessionProgress(events=(), ended=None, next_due=at(15 * 60))

    clock.set(5)
    join(use_cases, MEMBER_A)
    progress = advance(use_cases, clock, 5)
    assert (progress.events, progress.next_due) == ((), at(15 * 60))

    begin(use_cases, clock, 40)
    progress = advance(use_cases, clock, 40)
    assert progress.events == (MemberWarned(MEMBER_A),)
    assert progress.next_due == at(END)  # nothing happens by itself until the session's end

    clock.set(100)
    join(use_cases, MEMBER_B)
    next_turn(use_cases)  # A has the turn
    assert advance(use_cases, clock, 100).events == (MemberWarned(MEMBER_B),)
    assert advance(use_cases, clock, 1000).events == ()  # A still has the turn
    next_turn(use_cases)  # B has the turn
    assert advance(use_cases, clock, 1001).events == ()

    assert advance(use_cases, clock, END - 1).ended is None
    progress = advance(use_cases, clock, END)
    assert progress.events == ()
    assert progress.ended is not None
    assert (progress.ended.reason, progress.ended.turns_taken) == (EndReason.TIME_UP, 2)
    assert progress.next_due is None
    assert sessions.sessions == {}
    assert history.ended == {SESSION_ID: EndReason.TIME_UP}


def test_advancing_a_channel_without_a_session_reports_nothing(use_cases, clock):
    start(use_cases, clock)
    assert advance(use_cases, clock, 60, channel_id=OTHER_CHANNEL_ID) == SessionProgress(
        events=(), ended=None, next_due=None
    )


def test_what_advance_changes_is_saved(use_cases, clock, sessions):
    start(use_cases, clock)
    advance(use_cases, clock, 40)
    assert sessions.sessions[CHANNEL_ID].warned_id == MEMBER_A
    assert advance(use_cases, clock, 41).events == ()  # told once


def test_a_session_not_started_in_time_is_cancelled_and_not_recorded(use_cases, clock, sessions, history):
    open_session(use_cases)
    join(use_cases, MEMBER_A)
    assert advance(use_cases, clock, 15 * 60 - 1).ended is None
    progress = advance(use_cases, clock, 15 * 60)
    assert progress.ended is not None
    assert (progress.ended.reason, progress.ended.started_at) == (EndReason.NOT_STARTED, None)
    assert progress.next_due is None
    assert sessions.sessions == {}
    assert (history.started, history.ended) == ({}, {})


def test_a_pause_that_lasts_too_long_resumes_by_itself(use_cases, clock):
    start(use_cases, clock)
    clock.set(100)
    asyncio.run(use_cases.set_paused.execute(SetPausedRequest(CHANNEL_ID, MODERATOR_ID, True)))
    assert advance(use_cases, clock, 101).next_due == at(100 + 30 * 60)
    progress = advance(use_cases, clock, 100 + 30 * 60)
    assert PauseTimedOut() in progress.events
    assert progress.next_due == at(END + 30 * 60)
