"""Opening a session, its moderator and its time; then starting it."""

from datetime import timedelta

import pytest

from bot.core.domain.errors import (
    AlreadyStarted,
    InvalidSessionTime,
    ModeratorNotInVoice,
    NotTheModerator,
    QueueIsEmpty,
    SessionAlreadyRunning,
)
from tests.fakes import (
    CHANNEL_ID,
    GUILD_ID,
    MEMBER_A,
    MODERATOR_ID,
    OTHER_CHANNEL_ID,
    OTHER_VOICE_ID,
    SESSION_ID,
    VOICE_ID,
    at,
    begin,
    join,
    open_session,
)

# --- Opening ------------------------------------------------------------------


def test_the_member_who_opens_the_session_moderates_it(use_cases, sessions):
    open_session(use_cases, session_time="45")
    session = sessions.sessions[CHANNEL_ID]
    assert (session.session_id, session.guild_id, session.channel_id) == (SESSION_ID, GUILD_ID, CHANNEL_ID)
    assert session.moderator_id == MODERATOR_ID
    assert session.session_time == timedelta(minutes=45)
    assert (session.opened_at, session.started_at) == (at(0), None)
    assert session.queue == []
    assert session.current_id is None


def test_an_open_session_is_not_recorded_until_it_starts(use_cases, history):
    open_session(use_cases)
    assert history.started == {}


@pytest.mark.parametrize("session_time", ["1", "241", "half an hour", ""])
def test_an_invalid_time_opens_nothing(use_cases, sessions, session_time):
    with pytest.raises(InvalidSessionTime):
        open_session(use_cases, session_time=session_time)
    assert sessions.sessions == {}


def test_a_channel_has_one_session_at_a_time(use_cases, sessions):
    open_session(use_cases)
    with pytest.raises(SessionAlreadyRunning):
        open_session(use_cases, actor_id=MEMBER_A, session_id=SESSION_ID + 1)
    assert sessions.sessions[CHANNEL_ID].moderator_id == MODERATOR_ID


def test_another_channel_can_have_its_own_session(use_cases, sessions):
    open_session(use_cases)
    open_session(use_cases, actor_id=MEMBER_A, channel_id=OTHER_CHANNEL_ID, session_id=SESSION_ID + 1)
    assert sessions.sessions[OTHER_CHANNEL_ID].moderator_id == MEMBER_A


def test_a_session_opened_in_a_text_channel_is_for_the_moderators_voice_channel(use_cases, sessions, voice):
    voice.channels[MODERATOR_ID] = OTHER_VOICE_ID
    open_session(use_cases)
    assert sessions.sessions[CHANNEL_ID].voice_channel_id == OTHER_VOICE_ID


def test_a_session_opened_in_a_voice_channels_chat_is_for_that_voice_channel(use_cases, sessions, voice):
    voice.leave(MODERATOR_ID)  # the moderator needn't be in it
    open_session(use_cases, channel_id=OTHER_CHANNEL_ID, channel_is_voice=True)
    assert sessions.sessions[OTHER_CHANNEL_ID].voice_channel_id == OTHER_CHANNEL_ID


def test_a_moderator_in_no_voice_channel_cannot_open_a_session_in_a_text_channel(use_cases, sessions, voice):
    voice.leave(MODERATOR_ID)
    with pytest.raises(ModeratorNotInVoice):
        open_session(use_cases)
    assert sessions.sessions == {}


def test_the_session_is_for_the_voice_channel_chosen_when_it_opens(use_cases, sessions, voice):
    open_session(use_cases)
    voice.channels[MODERATOR_ID] = OTHER_VOICE_ID  # the moderator moves afterwards
    assert sessions.sessions[CHANNEL_ID].voice_channel_id == VOICE_ID


# --- Starting -----------------------------------------------------------------


def test_the_moderator_starts_the_session_and_its_start_is_recorded(use_cases, clock, sessions, history):
    open_session(use_cases)
    join(use_cases, MEMBER_A)
    begin(use_cases, clock, 40)
    session = sessions.sessions[CHANNEL_ID]
    assert (session.started_at, session.ends_at) == (at(40), at(40 + 30 * 60))
    assert session.current_id is None  # nobody has the turn until the moderator clicks Next
    assert list(history.started) == [SESSION_ID]
    assert history.ended == {}


def test_only_the_moderator_can_start_the_session(use_cases, clock, sessions, history):
    open_session(use_cases)
    join(use_cases, MEMBER_A)
    with pytest.raises(NotTheModerator):
        begin(use_cases, clock, actor_id=MEMBER_A)
    assert not sessions.sessions[CHANNEL_ID].started
    assert history.started == {}


def test_the_session_cannot_start_with_nobody_in_the_queue(use_cases, clock, sessions, history):
    open_session(use_cases)
    with pytest.raises(QueueIsEmpty):
        begin(use_cases, clock)
    assert not sessions.sessions[CHANNEL_ID].started
    assert history.started == {}


def test_the_session_starts_only_once(use_cases, clock, sessions, history):
    open_session(use_cases)
    join(use_cases, MEMBER_A)
    begin(use_cases, clock, 40)
    with pytest.raises(AlreadyStarted):
        begin(use_cases, clock, 50)
    assert sessions.sessions[CHANNEL_ID].started_at == at(40)
    assert list(history.started) == [SESSION_ID]


def test_a_session_whose_start_cannot_be_recorded_still_runs(use_cases, clock, sessions, history):
    open_session(use_cases)
    join(use_cases, MEMBER_A)
    history.start_error = RuntimeError("database is locked")
    with pytest.raises(RuntimeError):
        begin(use_cases, clock)
    assert sessions.sessions[CHANNEL_ID].started
