"""The rules of the TurnSession entity: starting, the queue, the moderator's Next, and when the session ends.

Times are in seconds after T0, when the session is opened. The moderator
starts it at 40. With the default 30 minutes, its time is up at 1840. Turns
have no time of their own: they change only when the moderator clicks Next.
"""

from datetime import timedelta

import pytest

from bot.core.domain.errors import (
    AlreadyInQueue,
    AlreadyModerator,
    AlreadyStarted,
    InvalidExtension,
    NotInQueue,
    NotInVoiceChannel,
    NotStartedYet,
    QueueClosed,
    QueueIsEmpty,
)
from bot.core.domain.turn_session import EndReason, MemberWarned, PauseTimedOut, TurnPassed
from tests.fakes import (
    MEMBER_A,
    MEMBER_B,
    MEMBER_C,
    MODERATOR_ID,
    OTHER_VOICE_ID,
    VOICE_ID,
    at,
    new_session,
    started_session,
)

END = 40 + 30 * 60  # when a default session's time is up


def warned(member_id):
    return [MemberWarned(member_id)]


def a_has_the_turn(session_minutes=30, others=()):
    """A started session where the moderator has given MEMBER_A the turn, with others waiting after them."""
    session = started_session(session_minutes=session_minutes)
    session.advance(at(40))
    session.next_turn()
    for member_id in others:
        session.join(member_id, VOICE_ID)
    return session


# --- Opening and starting -----------------------------------------------------


def test_a_new_session_waits_for_its_moderator_to_start_it():
    session = new_session()
    assert session.moderator_id == MODERATOR_ID
    assert session.queue == []
    assert not session.started
    assert (session.started_at, session.ends_at, session.current_id) == (None, None, None)
    assert session.advance(at(0)) == []
    assert session.next_due(at(0)) == at(15 * 60)  # when it is cancelled


def test_members_can_join_and_leave_before_the_start_and_nobody_is_told_anything():
    session = new_session()
    session.join(MEMBER_A, VOICE_ID)
    session.join(MEMBER_B, VOICE_ID)
    session.leave(MEMBER_A)
    assert session.advance(at(100)) == []
    assert session.queue == [MEMBER_B]


def test_starting_starts_the_countdown_but_gives_nobody_the_turn():
    session = started_session(members=(MEMBER_A, MEMBER_B))
    assert session.started
    assert session.started_at == at(40)
    assert session.ends_at == at(END)
    assert session.current_id is None
    assert session.queue == [MEMBER_A, MEMBER_B]
    # The first member in the queue is told at once that they are next.
    assert session.advance(at(40)) == warned(MEMBER_A)
    assert session.next_due(at(40)) == at(END)


def test_a_session_cannot_start_with_nobody_in_the_queue():
    session = new_session()
    with pytest.raises(QueueIsEmpty):
        session.start(at(40))
    assert not session.started


def test_a_session_starts_only_once():
    session = started_session()
    with pytest.raises(AlreadyStarted):
        session.start(at(50))
    assert session.started_at == at(40)


def test_a_session_not_started_within_15_minutes_is_cancelled():
    session = new_session()
    session.join(MEMBER_A, VOICE_ID)
    assert session.advance(at(15 * 60 - 1)) == []
    assert session.ended is None
    assert session.advance(at(15 * 60)) == []
    assert session.ended is not None
    assert (session.ended.reason, session.ended.started_at, session.ended.turns_taken) == (
        EndReason.NOT_STARTED,
        None,
        0,
    )
    assert session.next_due(at(15 * 60)) is None


def test_a_started_session_is_not_cancelled_after_15_minutes():
    session = a_has_the_turn()
    session.advance(at(15 * 60))
    assert session.ended is None


# --- The queue ----------------------------------------------------------------


def test_members_join_at_the_back_of_the_queue():
    session = new_session()
    assert [session.join(member_id, VOICE_ID) for member_id in (MEMBER_A, MEMBER_B, MEMBER_C)] == [1, 2, 3]
    assert session.queue == [MEMBER_A, MEMBER_B, MEMBER_C]


def test_a_member_cannot_join_twice():
    session = new_session()
    session.join(MEMBER_A, VOICE_ID)
    session.join(MEMBER_B, VOICE_ID)
    with pytest.raises(AlreadyInQueue) as refusal:
        session.join(MEMBER_B, VOICE_ID)
    assert refusal.value.position == 2
    assert session.queue == [MEMBER_A, MEMBER_B]


def test_leaving_moves_everyone_behind_up():
    session = new_session()
    for member_id in (MEMBER_A, MEMBER_B, MEMBER_C):
        session.join(member_id, VOICE_ID)
    session.leave(MEMBER_A)
    assert session.queue == [MEMBER_B, MEMBER_C]


@pytest.mark.parametrize("voice_channel_id", [None, OTHER_VOICE_ID])
def test_only_members_in_the_sessions_voice_channel_can_join(voice_channel_id):
    session = new_session()
    with pytest.raises(NotInVoiceChannel) as refusal:
        session.join(MEMBER_A, voice_channel_id)
    assert refusal.value.voice_channel_id == VOICE_ID
    assert session.queue == []


def test_nobody_else_can_join_a_closed_queue_but_its_members_keep_their_places():
    session = new_session()
    session.join(MEMBER_A, VOICE_ID)
    session.join(MEMBER_B, VOICE_ID)
    assert session.set_queue_open(False) is True
    with pytest.raises(QueueClosed):
        session.join(MEMBER_C, VOICE_ID)
    with pytest.raises(AlreadyInQueue):  # more useful than "closed" to a member in it
        session.join(MEMBER_B, VOICE_ID)
    session.leave(MEMBER_A)
    assert session.queue == [MEMBER_B]


def test_a_reopened_queue_can_be_joined_again():
    session = new_session()
    session.set_queue_open(False)
    assert session.set_queue_open(False) is False  # no change
    assert session.set_queue_open(True) is True
    assert session.join(MEMBER_A, VOICE_ID) == 1


def test_the_member_whose_turn_it_is_can_join_again_for_another_turn():
    session = a_has_the_turn()
    assert session.join(MEMBER_A, VOICE_ID) == 1
    assert session.next_turn() == TurnPassed(previous_id=MEMBER_A, member_id=MEMBER_A)


def test_the_member_whose_turn_it_is_cannot_join_again_once_the_queue_is_closed():
    session = a_has_the_turn()
    session.set_queue_open(False)
    with pytest.raises(QueueClosed):
        session.join(MEMBER_A, VOICE_ID)


def test_a_member_not_in_the_queue_cannot_leave_it():
    with pytest.raises(NotInQueue):
        new_session().leave(MEMBER_A)


# --- Next: the moderator gives the turn ---------------------------------------


def test_next_gives_the_turn_to_the_first_member_in_the_queue():
    session = started_session(members=(MEMBER_A, MEMBER_B))
    assert session.next_turn() == TurnPassed(previous_id=None, member_id=MEMBER_A)
    assert session.current_id == MEMBER_A
    assert session.queue == [MEMBER_B]
    assert session.turns_taken == 1


def test_next_again_ends_the_turn_and_gives_it_to_the_next_member():
    session = a_has_the_turn(others=[MEMBER_B, MEMBER_C])
    assert session.next_turn() == TurnPassed(previous_id=MEMBER_A, member_id=MEMBER_B)
    assert session.next_turn() == TurnPassed(previous_id=MEMBER_B, member_id=MEMBER_C)
    assert session.turns_taken == 3
    assert session.queue == []


def test_turns_are_not_timed_and_never_change_by_themselves():
    session = a_has_the_turn(others=[MEMBER_B])
    session.advance(at(41))
    for seconds in (60, 240, 250, 1000, END - 1):
        session.advance(at(seconds))
        assert session.current_id == MEMBER_A
    assert session.queue == [MEMBER_B]
    assert session.next_due(at(1000)) == at(END)  # nothing is due before the session's end


def test_next_with_nobody_in_the_queue_ends_the_turn_and_nobody_has_it():
    session = a_has_the_turn()
    assert session.next_turn() == TurnPassed(previous_id=MEMBER_A, member_id=None)
    assert session.current_id is None
    assert session.turns_taken == 1
    assert session.ended is None  # the session waits for members to join


def test_next_with_nobody_to_give_the_turn_to_is_refused():
    session = a_has_the_turn()
    session.next_turn()
    with pytest.raises(QueueIsEmpty):
        session.next_turn()


def test_next_is_refused_before_the_start():
    session = new_session()
    session.join(MEMBER_A, VOICE_ID)
    with pytest.raises(NotStartedYet):
        session.next_turn()
    assert session.queue == [MEMBER_A]


def test_a_member_not_in_the_voice_channel_when_next_comes_to_them_is_skipped():
    session = started_session(members=(MEMBER_A, MEMBER_B, MEMBER_C))
    assert session.next_turn(in_voice={MEMBER_C}) == TurnPassed(
        previous_id=None, member_id=MEMBER_C, skipped=(MEMBER_A, MEMBER_B)
    )
    assert session.queue == []
    assert session.turns_taken == 1  # skipped members took no turn


def test_when_nobody_in_the_queue_is_in_the_voice_channel_the_turn_ends_and_they_are_skipped():
    session = a_has_the_turn(others=[MEMBER_B])
    assert session.next_turn(in_voice=set()) == TurnPassed(
        previous_id=MEMBER_A, member_id=None, skipped=(MEMBER_B,)
    )
    assert session.queue == []


def test_members_who_are_there_are_not_skipped():
    session = started_session(members=(MEMBER_A, MEMBER_B))
    assert session.next_turn(in_voice={MEMBER_A, MEMBER_B}).member_id == MEMBER_A


# --- Telling the member who is next -------------------------------------------


def test_the_first_member_is_told_only_once():
    session = started_session()
    assert session.advance(at(40)) == warned(MEMBER_A)
    assert session.advance(at(41)) == []


def test_after_next_the_new_first_member_is_told_they_are_next():
    session = started_session(members=(MEMBER_A, MEMBER_B, MEMBER_C))
    session.advance(at(40))
    session.next_turn()
    assert session.advance(at(50)) == warned(MEMBER_B)
    session.next_turn()
    assert session.advance(at(60)) == warned(MEMBER_C)
    session.next_turn()
    assert session.advance(at(70)) == []  # nobody is left in the queue


def test_a_member_who_joins_an_empty_queue_is_told_at_once():
    session = a_has_the_turn()
    assert session.advance(at(100)) == []
    session.join(MEMBER_B, VOICE_ID)
    assert session.advance(at(101)) == warned(MEMBER_B)


def test_when_the_member_told_leaves_the_next_in_line_is_told():
    session = a_has_the_turn(others=[MEMBER_B, MEMBER_C])
    assert session.advance(at(100)) == warned(MEMBER_B)
    session.leave(MEMBER_B)
    assert session.advance(at(101)) == warned(MEMBER_C)


def test_a_member_told_who_leaves_and_comes_back_first_is_told_again():
    session = a_has_the_turn(others=[MEMBER_B])
    session.advance(at(100))
    session.leave(MEMBER_B)
    session.join(MEMBER_B, VOICE_ID)
    assert session.advance(at(101)) == warned(MEMBER_B)


def test_the_member_whose_turn_it_is_is_not_told_they_are_next_when_they_join_again():
    session = a_has_the_turn()
    session.join(MEMBER_A, VOICE_ID)
    assert session.advance(at(100)) == []
    session.join(MEMBER_B, VOICE_ID)
    session.next_turn()  # A has the turn again
    assert session.advance(at(101)) == warned(MEMBER_B)


def test_a_skipped_member_is_not_told_again():
    session = started_session(members=(MEMBER_A, MEMBER_B, MEMBER_C))
    assert session.advance(at(40)) == warned(MEMBER_A)
    session.next_turn(in_voice={MEMBER_B, MEMBER_C})  # A is skipped, B has the turn
    assert session.advance(at(50)) == warned(MEMBER_C)


# --- Pausing ------------------------------------------------------------------


def test_a_session_cannot_be_paused_before_it_starts():
    session = new_session()
    with pytest.raises(NotStartedYet):
        session.set_paused(True, at(10))
    assert session.set_paused(False, at(10)) is False  # nothing to resume


def test_a_paused_session_does_not_end_when_its_time_was_up():
    session = a_has_the_turn()
    assert session.set_paused(True, at(150)) is True
    assert session.set_paused(True, at(160)) is False  # paused already
    assert session.advance(at(END + 5)) == []
    assert session.ended is None
    assert session.next_due(at(END + 5)) == at(150 + 30 * 60)  # when it resumes by itself


def test_resuming_moves_the_end_later_by_the_length_of_the_pause():
    session = a_has_the_turn()
    session.set_paused(True, at(150))
    assert session.set_paused(False, at(300)) is True  # a pause of 150 seconds
    assert session.ends_at == at(END + 150)
    assert session.current_id == MEMBER_A
    session.advance(at(END + 149))
    assert session.ended is None
    session.advance(at(END + 150))
    assert session.ended is not None and session.ended.reason == EndReason.TIME_UP


def test_the_moderator_can_still_give_the_turn_during_a_pause_and_the_next_member_is_told():
    session = a_has_the_turn(others=[MEMBER_B, MEMBER_C])
    session.advance(at(100))
    session.set_paused(True, at(150))
    assert session.next_turn() == TurnPassed(previous_id=MEMBER_A, member_id=MEMBER_B)
    assert session.advance(at(160)) == warned(MEMBER_C)


def test_a_pause_ends_by_itself_after_30_minutes():
    session = a_has_the_turn()
    session.set_paused(True, at(100))
    assert session.advance(at(100 + 30 * 60 - 1)) == []
    assert session.advance(at(100 + 30 * 60 + 5)) == [PauseTimedOut()]
    assert not session.paused
    # It resumed when the 30 minutes were over: the session ends 30 minutes later.
    assert session.ends_at == at(END + 30 * 60)
    assert session.current_id == MEMBER_A


# --- The session's time -------------------------------------------------------


def test_the_session_ends_when_its_time_is_up_and_the_turn_ends_with_it():
    session = a_has_the_turn(others=[MEMBER_B])
    session.next_turn()  # B has the turn
    assert session.advance(at(END - 1)) == []
    assert session.ended is None
    session.advance(at(END))
    assert session.ended is not None
    assert (session.ended.reason, session.ended.turns_taken, session.ended.started_at, session.ended.ended_at) == (
        EndReason.TIME_UP,
        2,
        at(40),
        at(END),
    )
    assert session.current_id is None
    assert session.next_due(at(END)) is None


def test_the_session_does_not_end_when_the_queue_is_empty():
    session = a_has_the_turn()
    session.next_turn()  # nobody has the turn, and nobody is in the queue
    session.advance(at(END - 1))
    assert session.ended is None


def test_nothing_happens_once_the_session_has_ended():
    session = started_session()
    session.end(EndReason.ENDED_BY_MODERATOR, at(50))
    assert session.advance(at(60)) == []
    assert session.ended is not None and session.ended.reason == EndReason.ENDED_BY_MODERATOR


def test_ending_again_keeps_the_first_reason():
    session = new_session()
    first = session.end(EndReason.ENDED_BY_MODERATOR, at(10))
    assert session.end(EndReason.INTERRUPTED, at(20)) is first
    assert first.started_at is None


# --- Hand over and add time ---------------------------------------------------


def test_the_moderator_can_hand_over_but_not_to_themselves():
    session = new_session()
    with pytest.raises(AlreadyModerator):
        session.hand_over(MODERATOR_ID)
    session.hand_over(MEMBER_A)
    assert session.moderator_id == MEMBER_A


def test_extending_moves_the_end():
    session = started_session()
    session.extend(timedelta(minutes=10))
    assert session.session_time == timedelta(minutes=40)
    assert session.ends_at == at(40 + 40 * 60)


def test_a_session_can_be_extended_before_it_starts():
    session = new_session()
    session.extend(timedelta(minutes=10))
    assert session.session_time == timedelta(minutes=40)
    assert session.ends_at is None
    session.join(MEMBER_A, VOICE_ID)
    session.start(at(40))
    assert session.ends_at == at(40 + 40 * 60)


def test_a_session_lasts_at_most_4_hours_with_its_extensions():
    session = new_session()
    assert session.max_extension == timedelta(hours=3, minutes=30)
    with pytest.raises(InvalidExtension) as refusal:
        session.extend(timedelta(hours=3, minutes=31))
    assert refusal.value.max_extension == timedelta(hours=3, minutes=30)
    session.extend(timedelta(hours=3, minutes=30))
    assert session.max_extension == timedelta(0)


def test_extending_refuses_less_than_a_minute():
    with pytest.raises(InvalidExtension):
        new_session().extend(timedelta(seconds=59))
