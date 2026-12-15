"""What the card and the moderator's popups read."""

import asyncio
from datetime import timedelta

import pytest

from bot.core.domain.errors import NoSessionHere, NotTheModerator
from bot.core.ports.driving.commands.moderator_controls import ModeratorRequest
from bot.core.ports.driving.queries.turn_session import (
    GetModeratedSessionRequest,
    ModeratedSession,
    SessionView,
)
from tests.fakes import (
    CHANNEL_ID,
    MEMBER_A,
    MEMBER_B,
    MODERATOR_ID,
    OTHER_CHANNEL_ID,
    VOICE_ID,
    at,
    join,
    next_turn,
    open_session,
    start,
)


def get_session(use_cases, channel_id=CHANNEL_ID):
    return asyncio.run(use_cases.get_session.execute(channel_id))


def get_moderated_session(use_cases, actor_id=MODERATOR_ID, channel_id=CHANNEL_ID):
    request = GetModeratedSessionRequest(channel_id=channel_id, actor_id=actor_id)
    return asyncio.run(use_cases.get_moderated_session.execute(request))


def test_the_card_shows_a_session_waiting_to_start(use_cases):
    open_session(use_cases)
    join(use_cases, MEMBER_A)
    assert get_session(use_cases) == SessionView(
        channel_id=CHANNEL_ID,
        moderator_id=MODERATOR_ID,
        voice_channel_id=VOICE_ID,
        session_time=timedelta(minutes=30),
        start_by=at(15 * 60),
        started_at=None,
        ends_at=None,
        current_id=None,
        queue=(MEMBER_A,),
        queue_open=True,
        paused_at=None,
        resumes_by=None,
        turns_taken=0,
    )
    assert not get_session(use_cases).started


def test_the_card_shows_the_session_before_the_first_turn(use_cases, clock):
    start(use_cases, clock)
    view = get_session(use_cases)
    assert view.started
    assert (view.started_at, view.ends_at) == (at(40), at(40 + 30 * 60))
    assert view.current_id is None
    assert view.queue == (MEMBER_A,)


def test_the_card_shows_whose_turn_it_is_and_who_is_waiting(use_cases, clock):
    start(use_cases, clock, members=(MEMBER_A, MEMBER_B))
    next_turn(use_cases)
    view = get_session(use_cases)
    assert view.current_id == MEMBER_A
    assert view.queue == (MEMBER_B,)
    assert view.turns_taken == 1


def test_there_is_no_card_without_a_running_session(use_cases):
    open_session(use_cases)
    assert get_session(use_cases, channel_id=OTHER_CHANNEL_ID) is None
    asyncio.run(use_cases.end_session.execute(ModeratorRequest(CHANNEL_ID, MODERATOR_ID)))
    assert get_session(use_cases) is None


def test_the_moderator_gets_what_their_popups_need(use_cases):
    open_session(use_cases)
    assert get_moderated_session(use_cases) == ModeratedSession(
        channel_id=CHANNEL_ID,
        max_extension=timedelta(hours=3, minutes=30),
    )


def test_anyone_else_is_refused_before_a_popup_opens(use_cases):
    open_session(use_cases)
    with pytest.raises(NotTheModerator):
        get_moderated_session(use_cases, actor_id=MEMBER_A)
    with pytest.raises(NoSessionHere):
        get_moderated_session(use_cases, channel_id=OTHER_CHANNEL_ID)
