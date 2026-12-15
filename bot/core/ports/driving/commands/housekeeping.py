"""Command ports for the work the bot does by itself, on a timer or in response to Discord events.

Moving a session along its timeline (cancelling it if it never starts,
resuming a pause that lasted too long, ending it when its time is up, and
telling the member first in the queue that they are next), ending a session
the bot can no longer run, and keeping the history in step after a restart.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime

from bot.core.domain.turn_session import SessionEnded, SessionEvent


@dataclass(frozen=True)
class SessionProgress:
    """What AdvanceSession did, and when to call it again."""

    events: tuple[SessionEvent, ...]
    """What members must be told, in order: MemberWarned and PauseTimedOut."""
    ended: SessionEnded | None
    """How the session ended, once it has. It is then gone, and next_due is None."""
    next_due: datetime | None
    """When to call AdvanceSession again, unless something changes first. None once there is no session."""


class AdvanceSessionUseCase(ABC):
    @abstractmethod
    async def execute(self, channel_id: int) -> SessionProgress:
        """Bring the channel's session up to now: tell the next member, resume a pause, or end it.

        Call it at next_due, and as soon as a command has changed the session.
        Once the session has ended, for any reason, this removes it, records
        its end, and reports how it ended. With no session in the channel, it
        reports nothing and next_due is None.
        """


class AbortSessionUseCase(ABC):
    @abstractmethod
    async def execute(self, channel_id: int) -> None:
        """End the channel's session at once, because the bot cannot run it, and record its end.

        For example, the channel was deleted, or the bot cannot post in it.
        Does nothing if the channel has no session.
        """


class EndInterruptedSessionsUseCase(ABC):
    @abstractmethod
    async def execute(self) -> None:
        """Record the end of every session in the history that is not running any more.

        Call it whenever the bot connects. A restart stops every session, and
        their ends would otherwise never be recorded.
        """
