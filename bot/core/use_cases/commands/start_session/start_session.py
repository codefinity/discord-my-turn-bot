"""The moderator starts the session they opened: its time starts counting down."""

from bot.core.ports.driven.active_sessions import ActiveSessions
from bot.core.ports.driven.clock import Clock
from bot.core.ports.driven.session_history import SessionHistory
from bot.core.ports.driving.commands.moderator_controls import ModeratorRequest, StartSessionUseCase
from bot.core.use_cases.session_access import require_moderator


class StartSession(StartSessionUseCase):
    def __init__(self, *, sessions: ActiveSessions, history: SessionHistory, clock: Clock) -> None:
        self._sessions = sessions
        self._history = history
        self._clock = clock

    async def execute(self, request: ModeratorRequest) -> None:
        now = await self._clock.now()
        session = await require_moderator(self._sessions, request.channel_id, request.actor_id)
        session.start(now)  # raises AlreadyStarted or QueueIsEmpty
        # Saved before anything slow, so a second click is refused, and a member
        # who joins meanwhile is not lost.
        await self._sessions.save(session)
        # The history records the sessions that ran. A session whose start
        # could not be recorded still runs; its end is then not recorded either.
        await self._history.record_start(session)
