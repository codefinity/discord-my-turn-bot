"""A member opens a session, becomes its moderator, and chooses its time."""

from bot.core.domain.errors import ModeratorNotInVoice
from bot.core.domain.turn_session import TurnSession, clean_session_time
from bot.core.ports.driven.active_sessions import ActiveSessions
from bot.core.ports.driven.clock import Clock
from bot.core.ports.driven.voice_presence import VoicePresence
from bot.core.ports.driving.commands.turn_session import OpenSessionRequest, OpenSessionUseCase


class OpenSession(OpenSessionUseCase):
    def __init__(self, *, sessions: ActiveSessions, voice: VoicePresence, clock: Clock) -> None:
        self._sessions = sessions
        self._voice = voice
        self._clock = clock

    async def execute(self, request: OpenSessionRequest) -> None:
        session_time = clean_session_time(request.session_time)
        # A session in a voice channel's text chat is for the members of that
        # voice channel. Elsewhere, it is for those of the moderator's.
        if request.channel_is_voice:
            voice_channel_id: int | None = request.channel_id
        else:
            voice_channel_id = await self._voice.voice_channel_of(
                guild_id=request.guild_id, member_id=request.actor_id
            )
        if voice_channel_id is None:
            raise ModeratorNotInVoice
        session = TurnSession.open(
            session_id=request.session_id,
            guild_id=request.guild_id,
            channel_id=request.channel_id,
            moderator_id=request.actor_id,
            voice_channel_id=voice_channel_id,
            session_time=session_time,
            now=await self._clock.now(),
        )
        # Not recorded in the history until it starts: see StartSession.
        await self._sessions.add(session)  # raises SessionAlreadyRunning
