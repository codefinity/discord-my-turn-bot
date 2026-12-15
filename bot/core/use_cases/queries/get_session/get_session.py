"""What the session's card shows."""

from bot.core.ports.driven.active_sessions import ActiveSessions
from bot.core.ports.driving.queries.turn_session import GetSessionUseCase, SessionView


class GetSession(GetSessionUseCase):
    def __init__(self, *, sessions: ActiveSessions) -> None:
        self._sessions = sessions

    async def execute(self, channel_id: int) -> SessionView | None:
        session = await self._sessions.get(channel_id)
        if session is None or session.ended is not None:
            return None
        return SessionView(
            channel_id=session.channel_id,
            moderator_id=session.moderator_id,
            voice_channel_id=session.voice_channel_id,
            session_time=session.session_time,
            start_by=session.start_by,
            started_at=session.started_at,
            ends_at=session.ends_at,
            current_id=session.current_id,
            queue=tuple(session.queue),
            queue_open=session.queue_open,
            paused_at=session.paused_at,
            resumes_by=session.resumes_by,
            turns_taken=session.turns_taken,
        )
