"""The line of text above the session's card that tells members what just happened, and mentions them.

The card is the bot's only message in the channel, so that it stays the last
one (see session_runner.py). What the bot has to tell members is therefore
the card's text: whose turn it is now, who is next, members skipped because
they weren't in the voice channel, the queue closed or reopened, the session
paused or resumed, and a new moderator. The members it is for are mentioned
once, when the card is posted with it; when the card is posted again to stay
at the bottom, the text stays but nobody is mentioned again.
"""

from dataclasses import dataclass

from bot.core.domain.turn_session import MemberWarned, TurnPassed

_JOIN_HINT = "Click **Join queue** to take a turn."


@dataclass(frozen=True)
class Notice:
    text: str
    mention_ids: tuple[int, ...]

    def and_then(self, later: "Notice") -> "Notice":
        """Both notices, for two things that happened at once."""
        return Notice(text=f"{self.text}\n{later.text}", mention_ids=self.mention_ids + later.mention_ids)


def heads_up_notice(event: MemberWarned) -> Notice:
    """The member is first in the queue: theirs is the next turn the moderator gives."""
    return Notice(
        text=f"\N{ALARM CLOCK} <@{event.member_id}>, you're next! Get ready.",
        mention_ids=(event.member_id,),
    )


def turn_passed_notice(passed: TurnPassed) -> Notice:
    """The moderator clicked Next. Only the member who has the turn now is mentioned."""
    lines = [
        f"\N{BLACK RIGHT-POINTING DOUBLE TRIANGLE WITH VERTICAL BAR} <@{member_id}> isn't in "
        "the voice channel, so their turn was skipped."
        for member_id in passed.skipped
    ]
    if passed.member_id is not None:
        lines.append(f"\N{HAPPY PERSON RAISING ONE HAND} <@{passed.member_id}>, it's your turn!")
        return Notice(text="\n".join(lines), mention_ids=(passed.member_id,))
    if passed.previous_id is not None:
        lines.append(f"\N{WHITE HEAVY CHECK MARK} <@{passed.previous_id}>'s turn is over.")
    lines.append(f"\N{HOURGLASS WITH FLOWING SAND} Nobody is in the queue. {_JOIN_HINT}")
    return Notice(text="\n".join(lines), mention_ids=())


def queue_notice(queue_open: bool) -> Notice:
    """The moderator closed the queue, or reopened it. Nobody is mentioned."""
    if queue_open:
        text = f"\N{OPEN LOCK} The moderator reopened the queue. {_JOIN_HINT}"
    else:
        text = "\N{LOCK} The moderator closed the queue: nobody else can join it."
    return Notice(text=text, mention_ids=())


def paused_notice() -> Notice:
    """The moderator paused the session. Nobody is mentioned."""
    return Notice(
        text="\N{DOUBLE VERTICAL BAR} The moderator paused the session: its countdown has stopped.",
        mention_ids=(),
    )


def resumed_notice(*, timed_out: bool) -> Notice:
    """The session resumed: the moderator resumed it, or its pause timed out. Nobody is mentioned."""
    if timed_out:
        text = "\N{BLACK RIGHT-POINTING TRIANGLE} The pause has lasted its longest, so the session has resumed."
    else:
        text = "\N{BLACK RIGHT-POINTING TRIANGLE} The moderator resumed the session."
    return Notice(text=text, mention_ids=())


def new_moderator_notice(moderator_id: int, previous_id: int) -> Notice:
    """Someone else moderates the session now. Only the new moderator is mentioned."""
    return Notice(
        text=f"\N{CROWN} <@{moderator_id}> is now the moderator of this session, "
        f"taking over from <@{previous_id}>.",
        mention_ids=(moderator_id,),
    )
