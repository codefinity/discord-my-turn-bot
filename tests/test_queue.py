"""Joining and leaving the queue through the use cases."""

import asyncio

import pytest

from bot.core.domain.errors import AlreadyInQueue, NoSessionHere, NotInQueue, NotInVoiceChannel
from bot.core.ports.driving.commands.moderator_controls import ModeratorRequest
from tests.fakes import (
    CHANNEL_ID,
    MEMBER_A,
    MEMBER_B,
    MEMBER_C,
    MODERATOR_ID,
    OTHER_CHANNEL_ID,
    OTHER_VOICE_ID,
    VOICE_ID,
    join,
    leave,
    open_session,
)


@pytest.fixture(autouse=True)
def session(use_cases):
    """A session waiting to start, with nobody in its queue. Members join a started one the same way."""
    open_session(use_cases)


def test_joining_returns_the_place_in_the_queue_and_saves_it(use_cases, sessions):
    assert [join(use_cases, MEMBER_A), join(use_cases, MEMBER_B)] == [1, 2]
    assert sessions.sessions[CHANNEL_ID].queue == [MEMBER_A, MEMBER_B]


def test_only_members_in_the_sessions_voice_channel_can_join(use_cases, sessions, voice):
    voice.leave(MEMBER_A)
    voice.channels[MEMBER_B] = OTHER_VOICE_ID
    for member_id in (MEMBER_A, MEMBER_B):
        with pytest.raises(NotInVoiceChannel) as refusal:
            join(use_cases, member_id)
        assert refusal.value.voice_channel_id == VOICE_ID
    assert sessions.sessions[CHANNEL_ID].queue == []


def test_the_moderator_can_take_a_turn_too(use_cases):
    assert join(use_cases, MODERATOR_ID) == 1


def test_joining_twice_is_refused_with_the_place(use_cases):
    join(use_cases, MEMBER_A)
    join(use_cases, MEMBER_B)
    with pytest.raises(AlreadyInQueue) as refusal:
        join(use_cases, MEMBER_B)
    assert refusal.value.position == 2


def test_leaving_takes_the_member_out_and_saves_it(use_cases, sessions):
    for member_id in (MEMBER_A, MEMBER_B, MEMBER_C):
        join(use_cases, member_id)
    leave(use_cases, MEMBER_B)
    assert sessions.sessions[CHANNEL_ID].queue == [MEMBER_A, MEMBER_C]
    assert join(use_cases, MEMBER_B) == 3


def test_leaving_when_not_in_the_queue_is_refused(use_cases):
    with pytest.raises(NotInQueue):
        leave(use_cases, MEMBER_A)


def test_there_is_no_queue_to_join_in_a_channel_without_a_session(use_cases):
    with pytest.raises(NoSessionHere):
        join(use_cases, MEMBER_A, channel_id=OTHER_CHANNEL_ID)
    with pytest.raises(NoSessionHere):
        leave(use_cases, MEMBER_A, channel_id=OTHER_CHANNEL_ID)


def test_there_is_no_queue_to_join_once_the_moderator_has_ended_the_session(use_cases):
    asyncio.run(use_cases.end_session.execute(ModeratorRequest(CHANNEL_ID, MODERATOR_ID)))
    with pytest.raises(NoSessionHere):
        join(use_cases, MEMBER_A)
