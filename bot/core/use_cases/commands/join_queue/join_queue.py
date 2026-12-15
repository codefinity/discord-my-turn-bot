"""A member in the session's voice channel joins the queue for a turn."""

from bot.core.ports.driven.active_sessions import ActiveSessions
from bot.core.ports.driven.voice_presence import VoicePresence
from bot.core.ports.driving.commands.turn_session import JoinQueueUseCase, MemberRequest
from bot.core.use_cases.session_access import require_session


class JoinQueue(JoinQueueUseCase):
    def __init__(self, *, sessions: ActiveSessions, voice: VoicePresence) -> None:
        self._sessions = sessions
        self._voice = voice

    async def execute(self, request: MemberRequest) -> int:
        session = await require_session(self._sessions, request.channel_id)
        voice_channel_id = await self._voice.voice_channel_of(
            guild_id=session.guild_id, member_id=request.actor_id
        )
        # The session may have changed, or ended, during the lookup.
        session = await require_session(self._sessions, request.channel_id)
        position = session.join(request.actor_id, voice_channel_id)  # raises NotInVoiceChannel
        await self._sessions.save(session)
        return position
