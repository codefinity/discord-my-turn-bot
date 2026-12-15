"""What the moderator's popups need, and a check that the member asking is the moderator."""

from bot.core.ports.driven.active_sessions import ActiveSessions
from bot.core.ports.driving.queries.turn_session import (
    GetModeratedSessionRequest,
    GetModeratedSessionUseCase,
    ModeratedSession,
)
from bot.core.use_cases.session_access import require_moderator


class GetModeratedSession(GetModeratedSessionUseCase):
    def __init__(self, *, sessions: ActiveSessions) -> None:
        self._sessions = sessions

    async def execute(self, request: GetModeratedSessionRequest) -> ModeratedSession:
        session = await require_moderator(self._sessions, request.channel_id, request.actor_id)
        return ModeratedSession(channel_id=session.channel_id, max_extension=session.max_extension)
