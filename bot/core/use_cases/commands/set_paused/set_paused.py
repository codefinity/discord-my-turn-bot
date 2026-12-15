"""The moderator pauses the session, or resumes it."""

from bot.core.ports.driven.active_sessions import ActiveSessions
from bot.core.ports.driven.clock import Clock
from bot.core.ports.driving.commands.moderator_controls import SetPausedRequest, SetPausedUseCase
from bot.core.use_cases.session_access import require_moderator


class SetPaused(SetPausedUseCase):
    def __init__(self, *, sessions: ActiveSessions, clock: Clock) -> None:
        self._sessions = sessions
        self._clock = clock

    async def execute(self, request: SetPausedRequest) -> bool:
        now = await self._clock.now()
        session = await require_moderator(self._sessions, request.channel_id, request.actor_id)
        changed = session.set_paused(request.paused, now)  # raises NotStartedYet
        await self._sessions.save(session)
        return changed
