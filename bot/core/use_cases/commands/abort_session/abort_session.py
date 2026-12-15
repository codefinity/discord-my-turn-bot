"""End a session the bot can no longer run, for example because its channel was deleted."""

from bot.core.domain.turn_session import EndReason
from bot.core.ports.driven.active_sessions import ActiveSessions
from bot.core.ports.driven.clock import Clock
from bot.core.ports.driven.session_history import SessionHistory
from bot.core.ports.driving.commands.housekeeping import AbortSessionUseCase


class AbortSession(AbortSessionUseCase):
    def __init__(self, *, sessions: ActiveSessions, history: SessionHistory, clock: Clock) -> None:
        self._sessions = sessions
        self._history = history
        self._clock = clock

    async def execute(self, channel_id: int) -> None:
        now = await self._clock.now()
        session = await self._sessions.get(channel_id)
        if session is None:
            return
        # A session the moderator had already ended keeps that reason.
        ended = session.end(EndReason.INTERRUPTED, now)
        await self._sessions.remove(channel_id)
        await self._history.record_end(session.session_id, ended.reason)
