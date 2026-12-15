"""The session: its moderator, the queue of members waiting for a turn, and whose turn it is.

A session is opened in one channel, for the members of one voice channel, and
waits there while they join its queue. The moderator can close the queue, so
that nobody else joins, and reopen it. When the moderator starts it, its total
time starts counting down.

Turns have no time limit and never change by themselves: the moderator gives
the turn to the first member in the queue with Next, and the turn lasts until
the moderator clicks Next again. A member who is not in the voice channel
when Next comes to them is skipped. The member first in the queue is told
that theirs is the next turn. The moderator can pause the session, which
stops its countdown, and resume it; a pause ends by itself after
MAX_PAUSE_TIME. The session ends when its total time is up or when its
moderator ends it. A session that is never started is cancelled after
START_TIME_LIMIT.

Nothing here reads the clock: whatever depends on time takes `now`, so the
rules can be tested without waiting.
"""

from collections.abc import Container
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum

from bot.core.domain.errors import (
    AlreadyInQueue,
    AlreadyModerator,
    AlreadyStarted,
    InvalidExtension,
    InvalidSessionTime,
    NotInQueue,
    NotInVoiceChannel,
    NotStartedYet,
    QueueClosed,
    QueueIsEmpty,
)

# How long an open session waits for its moderator to start it before it is
# cancelled, so a forgotten session doesn't keep its channel forever.
START_TIME_LIMIT = timedelta(minutes=15)

# How long a pause lasts at most. Then the session resumes by itself, so a
# pause the moderator forgot doesn't keep the channel forever.
MAX_PAUSE_TIME = timedelta(minutes=30)

# What the moderator may choose. The longest session counts its extensions.
MIN_SESSION_TIME = timedelta(minutes=2)
MAX_SESSION_TIME = timedelta(hours=4)
MIN_EXTENSION = timedelta(minutes=1)

# Enough digits for any duration allowed, and few enough for timedelta.
_MAX_MINUTE_DIGITS = 4


# --- Durations, as the moderator types them -----------------------------------


def parse_duration(raw: str) -> timedelta | None:
    """Read minutes ("5") or minutes and seconds ("1:30"). Return None if it is neither."""
    minutes, colon, seconds = raw.strip().partition(":")
    if not (minutes.isascii() and minutes.isdigit() and len(minutes) <= _MAX_MINUTE_DIGITS):
        return None
    if colon and not (len(seconds) == 2 and seconds.isascii() and seconds.isdigit() and int(seconds) < 60):
        return None
    return timedelta(minutes=int(minutes), seconds=int(seconds) if colon else 0)


def clean_session_time(raw: str) -> timedelta:
    """Return the session's total time, or raise InvalidSessionTime."""
    duration = parse_duration(raw)
    if duration is None or not MIN_SESSION_TIME <= duration <= MAX_SESSION_TIME:
        raise InvalidSessionTime
    return duration


# --- What happens in a session ------------------------------------------------


class EndReason(Enum):
    """Why a session ended. The values are stored in the session history."""

    TIME_UP = "time_up"
    ENDED_BY_MODERATOR = "ended_by_moderator"
    INTERRUPTED = "interrupted"  # the bot could not run it any more, for example after a restart
    # The moderator did not start it within START_TIME_LIMIT. Never stored:
    # the history only records sessions that started.
    NOT_STARTED = "not_started"


@dataclass(frozen=True)
class MemberWarned:
    """The member is first in the queue: the moderator's next Next gives them the turn."""

    member_id: int


@dataclass(frozen=True)
class PauseTimedOut:
    """The session was paused for MAX_PAUSE_TIME, so it resumed by itself."""


# What advance reports for the Discord client to tell members.
SessionEvent = MemberWarned | PauseTimedOut


@dataclass(frozen=True)
class TurnPassed:
    """What the moderator's Next did."""

    previous_id: int | None
    """The member whose turn ended, if anyone had it."""
    member_id: int | None
    """The member whose turn it is now; None if nobody in the queue could take it."""
    skipped: tuple[int, ...] = ()
    """The members first in the queue who were not in the voice channel, and left it."""


@dataclass(frozen=True)
class SessionEnded:
    """How a session ended, for its summary."""

    reason: EndReason
    moderator_id: int
    turns_taken: int
    started_at: datetime | None
    """None if the session ended before its moderator started it."""
    ended_at: datetime


@dataclass(eq=False)
class TurnSession:
    """A session in one channel. Use cases load it, call its methods and save it."""

    session_id: int
    guild_id: int
    channel_id: int
    moderator_id: int
    voice_channel_id: int
    """The voice channel the members take their turns in. Only its members can join the queue."""
    session_time: timedelta
    """The session's total time, extensions included. It counts down from started_at."""
    opened_at: datetime
    started_at: datetime | None = None
    """When the moderator started the session; None until then."""
    queue: list[int] = field(default_factory=list)
    """The members waiting for a turn, first in line first."""
    queue_open: bool = True
    """Whether members can join the queue. The moderator can close it, and reopen it."""
    current_id: int | None = None
    """The member whose turn it is: None before the moderator's first Next, and
    after a Next that found nobody in the queue."""
    warned_id: int | None = None
    """The member told that theirs is the next turn, while they are first in the queue."""
    turns_taken: int = 0
    paused_at: datetime | None = None
    """When the moderator paused the session; None while it runs."""
    paused_for: timedelta = timedelta(0)
    """How long the session's earlier pauses lasted, which moves its end that much later."""
    ended: SessionEnded | None = None

    @classmethod
    def open(
        cls,
        *,
        session_id: int,
        guild_id: int,
        channel_id: int,
        moderator_id: int,
        voice_channel_id: int,
        session_time: timedelta,
        now: datetime,
    ) -> "TurnSession":
        """A new session, waiting to be started, with the member who opened it as its moderator."""
        return cls(
            session_id=session_id,
            guild_id=guild_id,
            channel_id=channel_id,
            moderator_id=moderator_id,
            voice_channel_id=voice_channel_id,
            session_time=session_time,
            opened_at=now,
        )

    @property
    def started(self) -> bool:
        return self.started_at is not None

    @property
    def ends_at(self) -> datetime | None:
        """When the session's time is up, once it has started.

        While the session is paused, this is as it would be if the session
        resumed at paused_at: resuming moves it later by the length of the
        pause.
        """
        if self.started_at is None:
            return None
        return self.started_at + self.session_time + self.paused_for

    @property
    def paused(self) -> bool:
        return self.paused_at is not None

    @property
    def resumes_by(self) -> datetime | None:
        """When a paused session resumes by itself."""
        return self.paused_at + MAX_PAUSE_TIME if self.paused_at is not None else None

    @property
    def start_by(self) -> datetime:
        """When the session is cancelled if its moderator has not started it."""
        return self.opened_at + START_TIME_LIMIT

    # --- The queue ------------------------------------------------------------

    def join(self, member_id: int, voice_channel_id: int | None) -> int:
        """Put the member at the back of the queue, and return their place in it (1 is next).

        voice_channel_id is the voice channel the member is in, if any: only
        members in the session's voice channel can join, and only while the
        queue is open. The member whose turn it is may join again, for another
        turn. Raises AlreadyInQueue, QueueClosed or NotInVoiceChannel.
        """
        if member_id in self.queue:
            raise AlreadyInQueue(self.queue.index(member_id) + 1)
        if not self.queue_open:
            raise QueueClosed
        if voice_channel_id != self.voice_channel_id:
            raise NotInVoiceChannel(self.voice_channel_id)
        self.queue.append(member_id)
        return len(self.queue)

    def set_queue_open(self, queue_open: bool) -> bool:
        """Close the queue, so that nobody else can join it, or reopen it. Return whether it changed.

        Members in a closed queue keep their places, and can still leave it.
        """
        changed = queue_open != self.queue_open
        self.queue_open = queue_open
        return changed

    def leave(self, member_id: int) -> None:
        """Take the member out of the queue, or raise NotInQueue."""
        if member_id not in self.queue:
            raise NotInQueue
        self.queue.remove(member_id)
        if member_id == self.warned_id:
            # Whoever is now first in line is told instead (see advance). If
            # this member joins again and comes first, they are told again.
            self.warned_id = None

    # --- The moderator --------------------------------------------------------

    def start(self, now: datetime) -> None:
        """Start the session's countdown. Nobody has the turn until the moderator clicks Next.

        Raises AlreadyStarted, or QueueIsEmpty: a session needs someone in its
        queue to start.
        """
        if self.started:
            raise AlreadyStarted
        if not self.queue:
            raise QueueIsEmpty
        self.started_at = now

    def next_turn(self, in_voice: Container[int] | None = None) -> TurnPassed:
        """End the turn of the member who has it, and give the turn to the first member in the queue.

        in_voice holds the members in the session's voice channel now: the
        members first in the queue who are not in it are skipped, and leave
        it. With None, nobody is skipped. If nobody is left in the queue, the
        turn ends and nobody has it.

        Raises NotStartedYet before the session starts, and QueueIsEmpty when
        there is nothing to do: nobody has the turn and nobody is in the queue.
        """
        if not self.started:
            raise NotStartedYet
        if self.current_id is None and not self.queue:
            raise QueueIsEmpty
        previous_id = self.current_id
        skipped: list[int] = []
        while self.queue and in_voice is not None and self.queue[0] not in in_voice:
            skipped.append(self.queue.pop(0))
        self.current_id = self.queue.pop(0) if self.queue else None
        if self.current_id is not None:
            self.turns_taken += 1
        # The member told they were next has their turn now, or was skipped:
        # whoever is first in line now is told next (see advance).
        self.warned_id = None
        return TurnPassed(previous_id=previous_id, member_id=self.current_id, skipped=tuple(skipped))

    def set_paused(self, paused: bool, now: datetime) -> bool:
        """Pause the session, or resume it. Return whether it changed.

        A pause stops the session's countdown. Resuming moves its end later by
        the length of the pause. Turns are not timed, so the moderator can
        still give the turn during a pause. Raises NotStartedYet if the
        session hasn't started.
        """
        if not paused:
            if self.paused_at is None:
                return False
            self._resume(now)
            return True
        if not self.started:
            raise NotStartedYet
        if self.paused_at is not None:
            return False
        self.paused_at = now
        return True

    def _resume(self, now: datetime) -> None:
        assert self.paused_at is not None
        self.paused_for += max(now - self.paused_at, timedelta(0))
        self.paused_at = None

    def hand_over(self, member_id: int) -> None:
        """Make another member the moderator, or raise AlreadyModerator."""
        if member_id == self.moderator_id:
            raise AlreadyModerator
        self.moderator_id = member_id

    @property
    def max_extension(self) -> timedelta:
        """The most time that can still be added before the session reaches MAX_SESSION_TIME."""
        return max(MAX_SESSION_TIME - self.session_time, timedelta(0))

    def extend(self, extra: timedelta) -> None:
        """Make the session longer, or raise InvalidExtension. It may be started or not."""
        if not MIN_EXTENSION <= extra <= self.max_extension:
            raise InvalidExtension(self.max_extension)
        self.session_time += extra

    def end(self, reason: EndReason, now: datetime) -> SessionEnded:
        """End the session, unless it has ended already, and return how it ended."""
        if self.ended is None:
            self.current_id = None
            self.ended = SessionEnded(
                reason=reason,
                moderator_id=self.moderator_id,
                turns_taken=self.turns_taken,
                started_at=self.started_at,
                ended_at=now,
            )
        return self.ended

    # --- The timeline ---------------------------------------------------------

    def advance(self, now: datetime) -> list[SessionEvent]:
        """Bring the session up to `now`, and return what members must be told.

        Call it at next_due, and whenever the session changes. Before the
        session starts, it only cancels it once START_TIME_LIMIT is over. Once
        it has started, it resumes a pause that has lasted MAX_PAUSE_TIME, ends
        the session when its time is up (never during a pause), and tells the
        member first in the queue that theirs is the next turn, once.
        """
        if self.ended is not None:
            return []
        if self.started_at is None:
            if now >= self.start_by:
                self.end(EndReason.NOT_STARTED, now)
            return []

        events: list[SessionEvent] = []
        if self.paused_at is not None:
            resumes_at = self.paused_at + MAX_PAUSE_TIME
            if now >= resumes_at:
                self._resume(resumes_at)
                events.append(PauseTimedOut())
        if self.paused_at is None and now >= self._ends_at():
            self.end(EndReason.TIME_UP, now)
            return events
        if self.queue and self.queue[0] not in (self.warned_id, self.current_id):
            # The member whose turn it is may have joined again: they are
            # not told they are next while they still have the turn.
            self.warned_id = self.queue[0]
            events.append(MemberWarned(self.queue[0]))
        return events

    def next_due(self, now: datetime) -> datetime | None:
        """When advance must be called next if nothing else changes, or None once the session has ended."""
        if self.ended is not None:
            return None
        if self.started_at is None:
            return self.start_by
        if self.paused_at is not None:
            return self.paused_at + MAX_PAUSE_TIME
        return self._ends_at()

    def _ends_at(self) -> datetime:
        ends_at = self.ends_at
        assert ends_at is not None, "only a started session has an end"
        return ends_at
