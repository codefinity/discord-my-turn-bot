"""The moderator adds time to the session."""

from datetime import timedelta

from bot.core.domain.errors import InvalidExtension
from bot.core.domain.turn_session import parse_duration
from bot.core.ports.driven.active_sessions import ActiveSessions
from bot.core.ports.driving.commands.moderator_controls import (
    ExtendSessionRequest,
    ExtendSessionUseCase,
)
from bot.core.use_cases.session_access import require_moderator


class ExtendSession(ExtendSessionUseCase):
    def __init__(self, *, sessions: ActiveSessions) -> None:
        self._sessions = sessions

    async def execute(self, request: ExtendSessionRequest) -> timedelta:
        session = await require_moderator(self._sessions, request.channel_id, request.actor_id)
        extra = parse_duration(request.extra_time)
        if extra is None:
            raise InvalidExtension(session.max_extension)
        session.extend(extra)
        await self._sessions.save(session)
        return session.session_time
