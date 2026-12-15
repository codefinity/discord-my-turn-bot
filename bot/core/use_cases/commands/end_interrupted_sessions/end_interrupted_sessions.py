"""Keep the history in step with the sessions that are really running, after the bot (re)connects."""

from bot.core.domain.turn_session import EndReason
from bot.core.ports.driven.active_sessions import ActiveSessions
from bot.core.ports.driven.session_history import SessionHistory
from bot.core.ports.driving.commands.housekeeping import EndInterruptedSessionsUseCase


class EndInterruptedSessions(EndInterruptedSessionsUseCase):
    def __init__(self, *, sessions: ActiveSessions, history: SessionHistory) -> None:
        self._sessions = sessions
        self._history = history

    async def execute(self) -> None:
        for unfinished in await self._history.list_unfinished():
            # The bot also reconnects without restarting, and the sessions it
            # is running then carry on: only end the others.
            running = await self._sessions.get(unfinished.channel_id)
            if running is None or running.session_id != unfinished.session_id:
                await self._history.record_end(unfinished.session_id, EndReason.INTERRUPTED)
