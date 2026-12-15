"""What only the moderator can do: hand over, pause, close the queue, add time and end. (Start: see test_open_session.py; Next: test_next_turn.py.)"""

import asyncio
from datetime import timedelta

import pytest

from bot.core.domain.errors import (
    AlreadyInQueue,
    AlreadyModerator,
    BotCannotModerate,
    InvalidExtension,
    NoSessionHere,
    NotAServerMember,
    NotStartedYet,
    NotTheModerator,
    QueueClosed,
)
from bot.core.domain.turn_session import EndReason
from bot.core.ports.driving.commands.moderator_controls import (
    ExtendSessionRequest,
    ModeratorRequest,
    SetPausedRequest,
    SetQueueOpenRequest,
    TransferModeratorRequest,
)
from tests.fakes import (
    BOT_ID,
    CHANNEL_ID,
    MEMBER_A,
    MEMBER_B,
    MODERATOR_ID,
    OTHER_CHANNEL_ID,
    SESSION_ID,
    STRANGER_ID,
    advance,
    at,
    join,
    next_turn,
    open_session,
    start,
)


@pytest.fixture(autouse=True)
def session(use_cases, clock):
    """A session started at 40, with MEMBER_A in the queue."""
    start(use_cases, clock)


def transfer(use_cases, new_moderator_id, actor_id=MODERATOR_ID):
    request = TransferModeratorRequest(CHANNEL_ID, actor_id, new_moderator_id)
    asyncio.run(use_cases.transfer_moderator.execute(request))


def extend(use_cases, extra_time, actor_id=MODERATOR_ID):
    request = ExtendSessionRequest(CHANNEL_ID, actor_id, extra_time)
    return asyncio.run(use_cases.extend_session.execute(request))


def end(use_cases, actor_id=MODERATOR_ID):
    asyncio.run(use_cases.end_session.execute(ModeratorRequest(CHANNEL_ID, actor_id)))


# --- Transfer the moderator ---------------------------------------------------


def test_the_moderator_can_hand_the_session_over(use_cases, sessions):
    transfer(use_cases, MEMBER_A)
    assert sessions.sessions[CHANNEL_ID].moderator_id == MEMBER_A


def test_the_old_moderator_loses_the_controls_and_the_new_one_gets_them(use_cases):
    transfer(use_cases, MEMBER_A)
    with pytest.raises(NotTheModerator):
        next_turn(use_cases, actor_id=MODERATOR_ID)
    with pytest.raises(NotTheModerator):
        end(use_cases, actor_id=MODERATOR_ID)
    assert next_turn(use_cases, actor_id=MEMBER_A).member_id == MEMBER_A  # gives the turn to themselves
    transfer(use_cases, MEMBER_B, actor_id=MEMBER_A)


def test_only_the_moderator_can_hand_the_session_over(use_cases, sessions, members):
    with pytest.raises(NotTheModerator):
        transfer(use_cases, MEMBER_B, actor_id=MEMBER_A)
    assert sessions.sessions[CHANNEL_ID].moderator_id == MODERATOR_ID
    assert members.lookups == []


def test_the_moderator_cannot_hand_the_session_to_themselves(use_cases):
    with pytest.raises(AlreadyModerator):
        transfer(use_cases, MODERATOR_ID)


def test_a_bot_cannot_moderate(use_cases, sessions):
    with pytest.raises(BotCannotModerate):
        transfer(use_cases, BOT_ID)
    assert sessions.sessions[CHANNEL_ID].moderator_id == MODERATOR_ID


def test_the_new_moderator_must_be_in_the_server(use_cases):
    with pytest.raises(NotAServerMember):
        transfer(use_cases, STRANGER_ID)


def test_a_session_that_ends_while_the_member_is_looked_up_is_not_handed_over(
    use_cases, sessions, members
):
    members.during_lookup = lambda: sessions.sessions.clear()
    with pytest.raises(NoSessionHere):
        transfer(use_cases, MEMBER_A)
    assert sessions.sessions == {}  # not brought back by a save


# --- Pause the session -------------------------------------------------------


def set_paused(use_cases, paused, actor_id=MODERATOR_ID, channel_id=CHANNEL_ID):
    request = SetPausedRequest(channel_id, actor_id, paused)
    return asyncio.run(use_cases.set_paused.execute(request))


def test_the_moderator_can_pause_and_resume_the_session(use_cases, sessions, clock):
    clock.set(100)
    assert set_paused(use_cases, True) is True
    assert sessions.sessions[CHANNEL_ID].paused_at == at(100)
    assert set_paused(use_cases, True) is False
    clock.set(160)
    assert set_paused(use_cases, False) is True
    session = sessions.sessions[CHANNEL_ID]
    assert (session.paused_at, session.ends_at) == (None, at(40 + 30 * 60 + 60))


def test_only_the_moderator_can_pause_the_session(use_cases, sessions):
    with pytest.raises(NotTheModerator):
        set_paused(use_cases, True, actor_id=MEMBER_A)
    assert sessions.sessions[CHANNEL_ID].paused_at is None


def test_a_session_not_started_cannot_be_paused(use_cases):
    open_session(use_cases, channel_id=OTHER_CHANNEL_ID, session_id=SESSION_ID + 1)
    with pytest.raises(NotStartedYet):
        set_paused(use_cases, True, channel_id=OTHER_CHANNEL_ID)


# --- Close the queue ---------------------------------------------------------


def set_queue_open(use_cases, queue_open, actor_id=MODERATOR_ID):
    request = SetQueueOpenRequest(CHANNEL_ID, actor_id, queue_open)
    return asyncio.run(use_cases.set_queue_open.execute(request))


def test_the_moderator_can_close_the_queue_and_reopen_it(use_cases, sessions):
    assert set_queue_open(use_cases, False) is True
    assert sessions.sessions[CHANNEL_ID].queue_open is False
    with pytest.raises(QueueClosed):
        join(use_cases, MEMBER_B)
    with pytest.raises(AlreadyInQueue):
        join(use_cases, MEMBER_A)
    assert set_queue_open(use_cases, False) is False  # closed already
    assert set_queue_open(use_cases, True) is True
    assert join(use_cases, MEMBER_B) == 2


def test_only_the_moderator_can_close_the_queue(use_cases, sessions):
    with pytest.raises(NotTheModerator):
        set_queue_open(use_cases, False, actor_id=MEMBER_A)
    assert sessions.sessions[CHANNEL_ID].queue_open is True


# --- Add time -----------------------------------------------------------------


def test_adding_time_moves_the_end_and_returns_the_new_total(use_cases, sessions):
    assert extend(use_cases, "15") == timedelta(minutes=45)
    assert sessions.sessions[CHANNEL_ID].ends_at == at(40 + 45 * 60)


def test_only_the_moderator_can_add_time(use_cases, sessions):
    with pytest.raises(NotTheModerator):
        extend(use_cases, "15", actor_id=MEMBER_A)
    assert sessions.sessions[CHANNEL_ID].ends_at == at(40 + 30 * 60)


@pytest.mark.parametrize("extra_time", ["", "soon", "0", "0:59", "211"])
def test_adding_time_refuses_less_than_a_minute_or_more_than_the_4_hours_allow(use_cases, extra_time):
    with pytest.raises(InvalidExtension) as refusal:
        extend(use_cases, extra_time)
    assert refusal.value.max_extension == timedelta(hours=3, minutes=30)


# --- End the session ----------------------------------------------------------


def test_the_moderator_can_end_the_session_and_its_end_is_recorded(use_cases, history):
    end(use_cases)
    assert asyncio.run(use_cases.get_session.execute(CHANNEL_ID)) is None
    assert history.ended == {SESSION_ID: EndReason.ENDED_BY_MODERATOR}


def test_only_the_moderator_can_end_the_session(use_cases, history):
    with pytest.raises(NotTheModerator):
        end(use_cases, actor_id=MEMBER_A)
    assert asyncio.run(use_cases.get_session.execute(CHANNEL_ID)) is not None
    assert history.ended == {}


def test_the_next_advance_reports_how_the_session_ended_and_removes_it(use_cases, sessions, clock):
    next_turn(use_cases)  # A has the turn
    clock.set(100)
    end(use_cases)
    progress = advance(use_cases, clock, 101)
    assert progress.ended is not None
    assert (progress.ended.reason, progress.ended.turns_taken, progress.ended.ended_at) == (
        EndReason.ENDED_BY_MODERATOR,
        1,
        at(100),
    )
    assert progress.next_due is None
    assert sessions.sessions == {}


def test_a_new_session_can_be_opened_once_the_ended_one_is_removed(use_cases, clock):
    end(use_cases)
    advance(use_cases, clock, 41)
    open_session(use_cases, actor_id=MEMBER_A, session_id=SESSION_ID + 1)


def test_the_moderator_can_cancel_a_session_before_it_starts_and_nothing_is_recorded(
    use_cases, clock, history
):
    open_session(use_cases, channel_id=OTHER_CHANNEL_ID, session_id=SESSION_ID + 1)
    clock.set(100)
    asyncio.run(use_cases.end_session.execute(ModeratorRequest(OTHER_CHANNEL_ID, MODERATOR_ID)))
    progress = advance(use_cases, clock, 101, channel_id=OTHER_CHANNEL_ID)
    assert progress.ended is not None
    assert (progress.ended.reason, progress.ended.started_at) == (EndReason.ENDED_BY_MODERATOR, None)
    assert SESSION_ID + 1 not in history.started and SESSION_ID + 1 not in history.ended
