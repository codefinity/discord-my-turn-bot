"""Checks shared by the use cases that act on a running session."""

from bot.core.domain.errors import NoSessionHere, NotTheModerator
from bot.core.domain.turn_session import TurnSession
from bot.core.ports.driven.active_sessions import ActiveSessions


async def require_session(sessions: ActiveSessions, channel_id: int) -> TurnSession:
    """Return the channel's session, or raise NoSessionHere if it has none or it has ended."""
    session = await sessions.get(channel_id)
    if session is None or session.ended is not None:
        raise NoSessionHere
    return session


async def require_moderator(sessions: ActiveSessions, channel_id: int, actor_id: int) -> TurnSession:
    """Return the channel's session if the actor moderates it, or raise NoSessionHere or NotTheModerator."""
    session = await require_session(sessions, channel_id)
    if session.moderator_id != actor_id:
        raise NotTheModerator
    return session
