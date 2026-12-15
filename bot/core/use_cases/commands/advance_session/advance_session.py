"""Move a session along its timeline: cancel it, resume a pause, end it, or tell the next member."""

from bot.core.ports.driven.active_sessions import ActiveSessions
from bot.core.ports.driven.clock import Clock
from bot.core.ports.driven.session_history import SessionHistory
from bot.core.ports.driving.commands.housekeeping import AdvanceSessionUseCase, SessionProgress

_NO_SESSION = SessionProgress(events=(), ended=None, next_due=None)


class AdvanceSession(AdvanceSessionUseCase):
    def __init__(self, *, sessions: ActiveSessions, history: SessionHistory, clock: Clock) -> None:
        self._sessions = sessions
        self._history = history
        self._clock = clock

    async def execute(self, channel_id: int) -> SessionProgress:
        now = await self._clock.now()
        session = await self._sessions.get(channel_id)
        if session is None:
            return _NO_SESSION

        events = tuple(session.advance(now))
        if session.ended is not None:
            # It ended just now, or the moderator ended it since the last call.
            await self._sessions.remove(channel_id)
            # Does nothing if EndSession has recorded it already.
            await self._history.record_end(session.session_id, session.ended.reason)
            return SessionProgress(events=events, ended=session.ended, next_due=None)

        await self._sessions.save(session)
        return SessionProgress(events=events, ended=None, next_due=session.next_due(now))
