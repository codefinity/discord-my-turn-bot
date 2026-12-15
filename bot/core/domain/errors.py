"""Errors for requests the bot refuses because they break a business rule.

The Discord adapter turns each of these into a message for the member.
"""

from datetime import timedelta


class DomainError(Exception):
    """Base class for requests the bot refuses."""


# --- Opening a session --------------------------------------------------------


class InvalidSessionTime(DomainError):
    """The session's total time is not a duration, or is outside the range allowed."""


class SessionAlreadyRunning(DomainError):
    """The channel already has a session, and a channel has one at a time."""


class ModeratorNotInVoice(DomainError):
    """A session opened outside a voice channel takes the moderator's voice channel, and they are in none."""


# --- Any action on a session --------------------------------------------------


class NoSessionHere(DomainError):
    """The channel has no session, or its session has ended."""


# --- The queue ----------------------------------------------------------------


class AlreadyInQueue(DomainError):
    """The member is already waiting in the queue."""

    def __init__(self, position: int) -> None:
        super().__init__(position)
        self.position = position


class NotInQueue(DomainError):
    """The member is not waiting in the queue."""


class QueueClosed(DomainError):
    """The moderator has closed the queue, so nobody else can join it."""


class NotInVoiceChannel(DomainError):
    """Only members in the session's voice channel can join its queue."""

    def __init__(self, voice_channel_id: int) -> None:
        super().__init__(voice_channel_id)
        self.voice_channel_id = voice_channel_id


# --- The moderator ------------------------------------------------------------


class NotTheModerator(DomainError):
    """Only the session's moderator may do this."""


class NotStartedYet(DomainError):
    """The moderator tried to pause the session, or give the turn, before starting it."""


class AlreadyStarted(DomainError):
    """The moderator tried to start a session that has started already."""


class QueueIsEmpty(DomainError):
    """The moderator tried to start the session, or give the turn, with nobody in the queue."""


class AlreadyModerator(DomainError):
    """The moderator tried to hand the session over to themselves."""


class NotAServerMember(DomainError):
    """The member chosen as the new moderator is not in the server."""


class BotCannotModerate(DomainError):
    """The member chosen as the new moderator is a bot."""


class InvalidExtension(DomainError):
    """The time to add is not a duration, or would make the session too long."""

    def __init__(self, max_extension: timedelta) -> None:
        super().__init__(max_extension)
        self.max_extension = max_extension
