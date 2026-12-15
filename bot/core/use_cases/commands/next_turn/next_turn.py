"""The moderator clicks Next: the current turn ends, and the first member in the queue has the turn."""

from bot.core.domain.turn_session import TurnPassed
from bot.core.ports.driven.active_sessions import ActiveSessions
from bot.core.ports.driven.voice_presence import VoicePresence
from bot.core.ports.driving.commands.moderator_controls import ModeratorRequest, NextTurnUseCase
from bot.core.use_cases.session_access import require_moderator


class NextTurn(NextTurnUseCase):
    def __init__(self, *, sessions: ActiveSessions, voice: VoicePresence) -> None:
        self._sessions = sessions
        self._voice = voice

    async def execute(self, request: ModeratorRequest) -> TurnPassed:
        session = await require_moderator(self._sessions, request.channel_id, request.actor_id)
        # Who can take the turn: members not in the voice channel are skipped.
        in_voice = await self._voice.members_in(
            guild_id=session.guild_id, voice_channel_id=session.voice_channel_id
        )
        # The session may have changed, ended or changed hands during the lookup.
        session = await require_moderator(self._sessions, request.channel_id, request.actor_id)
        passed = session.next_turn(in_voice)  # raises NotStartedYet or QueueIsEmpty
        await self._sessions.save(session)
        return passed
