"""The moderator hands the session over to another member."""

from bot.core.domain.errors import BotCannotModerate, NotAServerMember
from bot.core.ports.driven.active_sessions import ActiveSessions
from bot.core.ports.driven.member_directory import MemberDirectory
from bot.core.ports.driving.commands.moderator_controls import (
    TransferModeratorRequest,
    TransferModeratorUseCase,
)
from bot.core.use_cases.session_access import require_moderator


class TransferModerator(TransferModeratorUseCase):
    def __init__(self, *, sessions: ActiveSessions, members: MemberDirectory) -> None:
        self._sessions = sessions
        self._members = members

    async def execute(self, request: TransferModeratorRequest) -> None:
        session = await require_moderator(self._sessions, request.channel_id, request.actor_id)
        member = await self._members.get_member(
            guild_id=session.guild_id, member_id=request.new_moderator_id
        )
        if member is None:
            raise NotAServerMember
        if member.is_bot:
            raise BotCannotModerate
        # Looking the member up can take a while: the session may have ended,
        # or changed hands, in the meantime.
        session = await require_moderator(self._sessions, request.channel_id, request.actor_id)
        session.hand_over(request.new_moderator_id)
        await self._sessions.save(session)
