"""Command ports for opening a session and for the members in its queue."""

from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass(frozen=True)
class OpenSessionRequest:
    session_id: int
    """A unique ID for the session, such as the ID of the interaction that opened it."""
    guild_id: int
    channel_id: int
    """The channel the session runs in. A channel has one session at a time."""
    channel_is_voice: bool
    """Whether that channel is a voice channel (its text chat). The session is then for its members."""
    actor_id: int
    """The member opening the session, who becomes its moderator."""
    session_time: str
    """The session's total time, as typed: minutes ("30") or minutes and seconds ("1:30")."""


@dataclass(frozen=True)
class MemberRequest:
    channel_id: int
    actor_id: int


class OpenSessionUseCase(ABC):
    @abstractmethod
    async def execute(self, request: OpenSessionRequest) -> None:
        """Open a session in the channel, with the actor as its moderator and nobody in its queue.

        The session is for the members of one voice channel: the channel
        itself if it is a voice channel, otherwise the one the moderator is in.
        Members can then join the queue; the session's time counts down once the
        moderator starts it (StartSession). A session not started within
        START_TIME_LIMIT is cancelled. Raises InvalidSessionTime,
        ModeratorNotInVoice, and SessionAlreadyRunning if the channel has a
        session already.
        """


class JoinQueueUseCase(ABC):
    @abstractmethod
    async def execute(self, request: MemberRequest) -> int:
        """Put the actor at the back of the queue, and return their place in it (1 is next).

        Only members in the session's voice channel can join, before or after
        the session starts, while the moderator has not closed the queue. The
        member whose turn it is may join again, for another turn. Raises
        NoSessionHere, AlreadyInQueue with the member's place, QueueClosed, or
        NotInVoiceChannel.
        """


class LeaveQueueUseCase(ABC):
    @abstractmethod
    async def execute(self, request: MemberRequest) -> None:
        """Take the actor out of the queue. Raises NoSessionHere or NotInQueue."""
