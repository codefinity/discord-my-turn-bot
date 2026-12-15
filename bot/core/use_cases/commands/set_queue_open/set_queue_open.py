"""The moderator closes the queue, so that nobody else joins it, or reopens it."""

from bot.core.ports.driven.active_sessions import ActiveSessions
from bot.core.ports.driving.commands.moderator_controls import SetQueueOpenRequest, SetQueueOpenUseCase
from bot.core.use_cases.session_access import require_moderator


class SetQueueOpen(SetQueueOpenUseCase):
    def __init__(self, *, sessions: ActiveSessions) -> None:
        self._sessions = sessions

    async def execute(self, request: SetQueueOpenRequest) -> bool:
        session = await require_moderator(self._sessions, request.channel_id, request.actor_id)
        changed = session.set_queue_open(request.queue_open)
        await self._sessions.save(session)
        return changed
