"""Command ports for what the moderator can do with their session.

Start it, give the turn to the next member (Next), pause it, close its queue,
hand it over, add time and end it.

Every command here checks that the member who acted (the actor) moderates the
session in the channel, and raises NoSessionHere or NotTheModerator if not.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import timedelta

from bot.core.domain.turn_session import TurnPassed


@dataclass(frozen=True)
class ModeratorRequest:
    channel_id: int
    actor_id: int


@dataclass(frozen=True)
class TransferModeratorRequest(ModeratorRequest):
    new_moderator_id: int


@dataclass(frozen=True)
class ExtendSessionRequest(ModeratorRequest):
    extra_time: str
    """The time to add, as typed: minutes ("10") or minutes and seconds ("2:30")."""


class StartSessionUseCase(ABC):
    @abstractmethod
    async def execute(self, request: ModeratorRequest) -> None:
        """Start the session: its total time starts counting down. Nobody has the turn until NextTurn.

        Raises AlreadyStarted, or QueueIsEmpty if nobody has joined the queue.
        The start is then recorded in the history. If that fails, the error is
        raised, but the session has started.
        """


class NextTurnUseCase(ABC):
    @abstractmethod
    async def execute(self, request: ModeratorRequest) -> TurnPassed:
        """End the current turn, if any, and give the turn to the first member in the queue.

        Members first in the queue who are not in the session's voice channel
        are skipped: they leave the queue. With nobody left in it, the turn
        ends and nobody has it. Returns whose turn ended, whose it is now and
        who was skipped. Raises NotStartedYet before the session starts, and
        QueueIsEmpty when nobody has the turn and nobody is in the queue.
        """


@dataclass(frozen=True)
class SetQueueOpenRequest(ModeratorRequest):
    queue_open: bool
    """False to close the queue, True to reopen it."""


class SetQueueOpenUseCase(ABC):
    @abstractmethod
    async def execute(self, request: SetQueueOpenRequest) -> bool:
        """Close the queue, so that nobody else can join it, or reopen it. Return whether it changed.

        Members already in a closed queue keep their places, and can still
        leave it. Works before and after the session starts.
        """


@dataclass(frozen=True)
class SetPausedRequest(ModeratorRequest):
    paused: bool
    """True to pause the session, False to resume it."""


class SetPausedUseCase(ABC):
    @abstractmethod
    async def execute(self, request: SetPausedRequest) -> bool:
        """Pause the session, or resume it. Return whether it changed.

        A pause stops the session's countdown; resuming carries on from where
        it stopped, so the session ends later. A pause ends by itself after
        MAX_PAUSE_TIME. Raises NotStartedYet when pausing a session that
        hasn't started.
        """


class TransferModeratorUseCase(ABC):
    @abstractmethod
    async def execute(self, request: TransferModeratorRequest) -> None:
        """Make another member the session's moderator. The actor loses the controls.

        Raises AlreadyModerator if the actor chose themselves, NotAServerMember
        if the member is not in the server, and BotCannotModerate for a bot.
        """


class ExtendSessionUseCase(ABC):
    @abstractmethod
    async def execute(self, request: ExtendSessionRequest) -> timedelta:
        """Make the session longer, started or not, and return its new total time.

        Raises InvalidExtension unless the time is at least MIN_EXTENSION, and
        keeps the session within MAX_SESSION_TIME.
        """


class EndSessionUseCase(ABC):
    @abstractmethod
    async def execute(self, request: ModeratorRequest) -> None:
        """End the session now, started or not, and record its end if it had started.

        The next AdvanceSession reports how it ended and removes it.
        """
