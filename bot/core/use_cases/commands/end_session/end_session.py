"""The moderator ends the session."""

from bot.core.domain.turn_session import EndReason
from bot.core.ports.driven.active_sessions import ActiveSessions
from bot.core.ports.driven.clock import Clock
from bot.core.ports.driven.session_history import SessionHistory
from bot.core.ports.driving.commands.moderator_controls import EndSessionUseCase, ModeratorRequest
from bot.core.use_cases.session_access import require_moderator


class EndSession(EndSessionUseCase):
    def __init__(self, *, sessions: ActiveSessions, history: SessionHistory, clock: Clock) -> None:
        self._sessions = sessions
        self._history = history
        self._clock = clock

    async def execute(self, request: ModeratorRequest) -> None:
        now = await self._clock.now()
        session = await require_moderator(self._sessions, request.channel_id, request.actor_id)
        ended = session.end(EndReason.ENDED_BY_MODERATOR, now)
        # The session stays, ended, until AdvanceSession reports how it ended
        # and removes it, so the Discord client can show its summary.
        await self._sessions.save(session)
        await self._history.record_end(session.session_id, ended.reason)
