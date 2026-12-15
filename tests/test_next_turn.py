"""Next: the moderator ends the current turn and gives the turn to the first member in the queue."""

import pytest

from bot.core.domain.errors import NoSessionHere, NotStartedYet, NotTheModerator, QueueIsEmpty
from bot.core.domain.turn_session import TurnPassed
from tests.fakes import (
    CHANNEL_ID,
    MEMBER_A,
    MEMBER_B,
    MEMBER_C,
    OTHER_CHANNEL_ID,
    OTHER_VOICE_ID,
    SESSION_ID,
    VOICE_ID,
    join,
    next_turn,
    open_session,
    start,
)


@pytest.fixture
def started(use_cases, clock):
    """A session started at 40, with MEMBER_A and MEMBER_B in the queue, and nobody has the turn."""
    start(use_cases, clock, members=(MEMBER_A, MEMBER_B))


@pytest.mark.usefixtures("started")
def test_the_moderator_gives_the_turn_one_member_at_a_time_and_it_is_saved(use_cases, sessions):
    assert next_turn(use_cases) == TurnPassed(previous_id=None, member_id=MEMBER_A)
    session = sessions.sessions[CHANNEL_ID]
    assert (session.current_id, session.queue, session.turns_taken) == (MEMBER_A, [MEMBER_B], 1)
    assert next_turn(use_cases) == TurnPassed(previous_id=MEMBER_A, member_id=MEMBER_B)
    assert next_turn(use_cases) == TurnPassed(previous_id=MEMBER_B, member_id=None)
    assert sessions.sessions[CHANNEL_ID].current_id is None
    with pytest.raises(QueueIsEmpty):
        next_turn(use_cases)


@pytest.mark.usefixtures("started")
@pytest.mark.parametrize("actor_id", [MEMBER_A, MEMBER_B])
def test_nobody_but_the_moderator_can_click_next_not_even_the_member_whose_turn_it_is(
    use_cases, sessions, actor_id
):
    next_turn(use_cases)  # A has the turn
    with pytest.raises(NotTheModerator):
        next_turn(use_cases, actor_id=actor_id)
    assert sessions.sessions[CHANNEL_ID].current_id == MEMBER_A


@pytest.mark.usefixtures("started")
def test_members_who_left_the_voice_channel_are_skipped(use_cases, sessions, voice):
    join(use_cases, MEMBER_C)
    voice.leave(MEMBER_A)
    voice.channels[MEMBER_B] = OTHER_VOICE_ID
    assert next_turn(use_cases) == TurnPassed(
        previous_id=None, member_id=MEMBER_C, skipped=(MEMBER_A, MEMBER_B)
    )
    assert sessions.sessions[CHANNEL_ID].queue == []


@pytest.mark.usefixtures("started")
def test_a_member_back_in_the_voice_channel_in_time_takes_their_turn(use_cases, voice):
    voice.leave(MEMBER_A)
    voice.channels[MEMBER_A] = VOICE_ID  # back before the moderator clicks Next
    assert next_turn(use_cases).member_id == MEMBER_A


def test_next_is_refused_before_the_start(use_cases, sessions):
    open_session(use_cases)
    join(use_cases, MEMBER_A)
    with pytest.raises(NotStartedYet):
        next_turn(use_cases)
    assert sessions.sessions[CHANNEL_ID].queue == [MEMBER_A]


def test_there_is_no_turn_to_give_without_a_session(use_cases):
    with pytest.raises(NoSessionHere):
        next_turn(use_cases, channel_id=OTHER_CHANNEL_ID)


@pytest.mark.usefixtures("started")
def test_a_session_that_ends_while_the_voice_channel_is_looked_up_is_not_brought_back(
    use_cases, sessions, voice
):
    voice.during_lookup = lambda: sessions.sessions.clear()
    with pytest.raises(NoSessionHere):
        next_turn(use_cases)
    assert sessions.sessions == {}


@pytest.mark.usefixtures("started")
def test_next_does_not_record_anything(use_cases, history):
    next_turn(use_cases)
    assert list(history.started) == [SESSION_ID]
    assert history.ended == {}
