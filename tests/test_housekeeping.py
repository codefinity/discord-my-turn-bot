"""Ending sessions the bot can no longer run, and keeping the history in step after a restart."""

import asyncio

from bot.core.domain.turn_session import EndReason
from bot.core.ports.driving.commands.moderator_controls import ModeratorRequest
from tests.fakes import (
    CHANNEL_ID,
    MEMBER_A,
    MODERATOR_ID,
    OTHER_CHANNEL_ID,
    SESSION_ID,
    new_session,
    open_session,
    start,
)


def abort(use_cases, channel_id=CHANNEL_ID):
    asyncio.run(use_cases.abort_session.execute(channel_id))


def test_abort_ends_the_session_at_once_and_records_it(use_cases, clock, sessions, history):
    start(use_cases, clock)
    abort(use_cases)
    assert sessions.sessions == {}
    assert history.ended == {SESSION_ID: EndReason.INTERRUPTED}


def test_abort_ends_a_session_not_started_yet_without_recording_it(use_cases, sessions, history):
    open_session(use_cases)
    abort(use_cases)
    assert sessions.sessions == {}
    assert (history.started, history.ended) == ({}, {})


def test_abort_does_nothing_in_a_channel_without_a_session(use_cases, clock, history):
    start(use_cases, clock)
    abort(use_cases, channel_id=OTHER_CHANNEL_ID)
    assert history.ended == {}


def test_abort_keeps_the_reason_of_a_session_the_moderator_ended(use_cases, clock, sessions, history):
    start(use_cases, clock)
    asyncio.run(use_cases.end_session.execute(ModeratorRequest(CHANNEL_ID, MODERATOR_ID)))
    abort(use_cases)
    assert sessions.sessions == {}
    assert history.ended == {SESSION_ID: EndReason.ENDED_BY_MODERATOR}


def test_sessions_that_stopped_with_the_bot_are_recorded_as_interrupted(use_cases, history):
    # The history knows a session that is not running: the bot restarted.
    history.started[SESSION_ID] = new_session()
    asyncio.run(use_cases.end_interrupted_sessions.execute())
    assert history.ended == {SESSION_ID: EndReason.INTERRUPTED}


def test_sessions_still_running_after_a_reconnect_are_left_alone(use_cases, clock, history):
    start(use_cases, clock)
    asyncio.run(use_cases.end_interrupted_sessions.execute())
    assert history.ended == {}


def test_an_old_session_in_a_channel_with_a_newer_one_is_recorded_as_interrupted(use_cases, clock, history):
    old_id = SESSION_ID - 1
    history.started[old_id] = new_session(session_id=old_id)
    start(use_cases, clock, moderator_id=MEMBER_A)
    start(use_cases, clock, channel_id=OTHER_CHANNEL_ID, session_id=SESSION_ID + 1)
    asyncio.run(use_cases.end_interrupted_sessions.execute())
    assert history.ended == {old_id: EndReason.INTERRUPTED}
