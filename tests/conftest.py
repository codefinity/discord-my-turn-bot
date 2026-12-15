import pytest

from bot.adapters.driving.discord.use_cases import UseCases
from bot.core.use_cases.commands.abort_session import AbortSession
from bot.core.use_cases.commands.advance_session import AdvanceSession
from bot.core.use_cases.commands.end_interrupted_sessions import EndInterruptedSessions
from bot.core.use_cases.commands.end_session import EndSession
from bot.core.use_cases.commands.extend_session import ExtendSession
from bot.core.use_cases.commands.join_queue import JoinQueue
from bot.core.use_cases.commands.leave_queue import LeaveQueue
from bot.core.use_cases.commands.next_turn import NextTurn
from bot.core.use_cases.commands.open_session import OpenSession
from bot.core.use_cases.commands.set_paused import SetPaused
from bot.core.use_cases.commands.set_queue_open import SetQueueOpen
from bot.core.use_cases.commands.start_session import StartSession
from bot.core.use_cases.commands.transfer_moderator import TransferModerator
from bot.core.use_cases.queries.get_moderated_session import GetModeratedSession
from bot.core.use_cases.queries.get_session import GetSession
from tests.fakes import FakeActiveSessions, FakeClock, FakeHistory, FakeMembers, FakeVoice


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def sessions() -> FakeActiveSessions:
    return FakeActiveSessions()


@pytest.fixture
def history() -> FakeHistory:
    return FakeHistory()


@pytest.fixture
def members() -> FakeMembers:
    return FakeMembers()


@pytest.fixture
def voice() -> FakeVoice:
    return FakeVoice()


@pytest.fixture
def use_cases(clock, sessions, history, members, voice) -> UseCases:
    """Every use case, wired to the fakes the same way main.build_use_cases wires the real adapters."""
    return UseCases(
        open_session=OpenSession(sessions=sessions, voice=voice, clock=clock),
        join_queue=JoinQueue(sessions=sessions, voice=voice),
        leave_queue=LeaveQueue(sessions=sessions),
        start_session=StartSession(sessions=sessions, history=history, clock=clock),
        next_turn=NextTurn(sessions=sessions, voice=voice),
        set_paused=SetPaused(sessions=sessions, clock=clock),
        set_queue_open=SetQueueOpen(sessions=sessions),
        transfer_moderator=TransferModerator(sessions=sessions, members=members),
        extend_session=ExtendSession(sessions=sessions),
        end_session=EndSession(sessions=sessions, history=history, clock=clock),
        advance_session=AdvanceSession(sessions=sessions, history=history, clock=clock),
        abort_session=AbortSession(sessions=sessions, history=history, clock=clock),
        end_interrupted_sessions=EndInterruptedSessions(sessions=sessions, history=history),
        get_session=GetSession(sessions=sessions),
        get_moderated_session=GetModeratedSession(sessions=sessions),
    )
