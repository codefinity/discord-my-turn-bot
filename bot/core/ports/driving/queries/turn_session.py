"""Query ports for what the session's card and the moderator's popups show."""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime, timedelta


@dataclass(frozen=True)
class SessionView:
    """Everything the session's card shows."""

    channel_id: int
    moderator_id: int
    voice_channel_id: int
    """The voice channel the members take their turns in."""
    session_time: timedelta
    """The session's total time, extensions included."""
    start_by: datetime
    """When the session is cancelled if its moderator has not started it."""
    started_at: datetime | None
    """None until the moderator starts the session."""
    ends_at: datetime | None
    """When the session's time is up; None until it starts.

    While the session is paused, it is as it would be if the session resumed
    at paused_at.
    """
    current_id: int | None
    """The member whose turn it is; None before the moderator's first Next, and when the queue ran out."""
    queue: tuple[int, ...]
    """The members waiting for a turn, first in line first."""
    queue_open: bool
    """False once the moderator has closed the queue."""
    paused_at: datetime | None
    """When the moderator paused the session; None while it runs."""
    resumes_by: datetime | None
    """When a paused session resumes by itself."""
    turns_taken: int

    @property
    def started(self) -> bool:
        return self.started_at is not None


@dataclass(frozen=True)
class GetModeratedSessionRequest:
    channel_id: int
    actor_id: int


@dataclass(frozen=True)
class ModeratedSession:
    """What the moderator's popups need."""

    channel_id: int
    max_extension: timedelta
    """The most time that can still be added."""


class GetSessionUseCase(ABC):
    @abstractmethod
    async def execute(self, channel_id: int) -> SessionView | None:
        """Return the channel's session, or None if it has none or its session has ended."""


class GetModeratedSessionUseCase(ABC):
    @abstractmethod
    async def execute(self, request: GetModeratedSessionRequest) -> ModeratedSession:
        """Return the channel's session if the actor moderates it.

        Raises NoSessionHere or NotTheModerator, so the UI can refuse a member
        before asking them for input. The commands check again when they run.
        """
