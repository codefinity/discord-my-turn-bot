"""The use cases the Discord adapter calls, each typed by its driving port.

main.py builds the implementations and hands them to the client. Commands
change something; queries only read.
"""

from dataclasses import dataclass

from bot.core.ports.driving.commands.housekeeping import (
    AbortSessionUseCase,
    AdvanceSessionUseCase,
    EndInterruptedSessionsUseCase,
)
from bot.core.ports.driving.commands.moderator_controls import (
    EndSessionUseCase,
    ExtendSessionUseCase,
    NextTurnUseCase,
    SetPausedUseCase,
    SetQueueOpenUseCase,
    StartSessionUseCase,
    TransferModeratorUseCase,
)
from bot.core.ports.driving.commands.turn_session import (
    JoinQueueUseCase,
    LeaveQueueUseCase,
    OpenSessionUseCase,
)
from bot.core.ports.driving.queries.turn_session import (
    GetModeratedSessionUseCase,
    GetSessionUseCase,
)


@dataclass(frozen=True)
class UseCases:
    # --- Commands ---
    # /myturn
    open_session: OpenSessionUseCase
    # The members' buttons
    join_queue: JoinQueueUseCase
    leave_queue: LeaveQueueUseCase
    # The moderator's buttons
    start_session: StartSessionUseCase
    next_turn: NextTurnUseCase
    set_paused: SetPausedUseCase
    set_queue_open: SetQueueOpenUseCase
    transfer_moderator: TransferModeratorUseCase
    extend_session: ExtendSessionUseCase
    end_session: EndSessionUseCase
    # The session's timeline, and other housekeeping
    advance_session: AdvanceSessionUseCase
    abort_session: AbortSessionUseCase
    end_interrupted_sessions: EndInterruptedSessionsUseCase

    # --- Queries ---
    get_session: GetSessionUseCase  # the card
    get_moderated_session: GetModeratedSessionUseCase  # the moderator's popups
