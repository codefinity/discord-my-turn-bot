"""Keeps the running sessions in memory only (driven adapter for the ActiveSessions port).

The timers that move sessions along live in the Discord client, so a restart
stops every session whether or not they are stored. The session history
records them in the database.
"""

from bot.core.domain.errors import SessionAlreadyRunning
from bot.core.domain.turn_session import TurnSession
from bot.core.ports.driven.active_sessions import ActiveSessions


class InMemoryActiveSessions(ActiveSessions):
    def __init__(self) -> None:
        self._sessions: dict[int, TurnSession] = {}  # channel ID -> its session

    async def add(self, session: TurnSession) -> None:
        if session.channel_id in self._sessions:
            raise SessionAlreadyRunning
        self._sessions[session.channel_id] = session

    async def get(self, channel_id: int) -> TurnSession | None:
        return self._sessions.get(channel_id)

    async def save(self, session: TurnSession) -> None:
        stored = self._sessions.get(session.channel_id)
        if stored is not None and stored.session_id == session.session_id:
            self._sessions[session.channel_id] = session

    async def remove(self, channel_id: int) -> None:
        self._sessions.pop(channel_id, None)
