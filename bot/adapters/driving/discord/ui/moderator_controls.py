"""Discord UI for the moderator's buttons, with the popup and picker they open.

Start session, Next (give the turn to the next member), Pause and Resume,
Close and Reopen queue, Add time, Transfer moderator and End session.

The buttons are on the session's card (see session_panel.py), where everyone
can click them. The use cases refuse anyone but the moderator.
"""

from datetime import timedelta
from typing import Any, cast

import discord

from bot.adapters.driving.discord.ui.messages import (
    client_of,
    explain,
    format_duration,
    refuse,
    reply,
    report_failure,
)
from bot.adapters.driving.discord.ui.notices import (
    new_moderator_notice,
    paused_notice,
    queue_notice,
    resumed_notice,
    turn_passed_notice,
)
from bot.core.domain.errors import DomainError, InvalidExtension
from bot.core.domain.turn_session import MIN_EXTENSION
from bot.core.ports.driving.commands.moderator_controls import (
    ExtendSessionRequest,
    ModeratorRequest,
    SetPausedRequest,
    SetQueueOpenRequest,
    TransferModeratorRequest,
)
from bot.core.ports.driving.queries.turn_session import (
    GetModeratedSessionRequest,
    ModeratedSession,
)


def _channel_id(interaction: discord.Interaction) -> int:
    return cast(int, interaction.channel_id)


def _moderator_request(interaction: discord.Interaction) -> ModeratorRequest:
    return ModeratorRequest(channel_id=_channel_id(interaction), actor_id=interaction.user.id)


async def moderated_session(interaction: discord.Interaction) -> ModeratedSession | None:
    """Return the channel's session to fill in a popup, or refuse a member who doesn't moderate it."""
    request = GetModeratedSessionRequest(
        channel_id=_channel_id(interaction), actor_id=interaction.user.id
    )
    try:
        return await client_of(interaction).use_cases.get_moderated_session.execute(request)
    except DomainError as error:
        await refuse(interaction, error)
        return None


# --- Start the session --------------------------------------------------------


async def start_session(interaction: discord.Interaction) -> None:
    """Start the session if the member moderates it. The card then shows the countdown."""
    # Acknowledge the click without a visible reply: the card changes, and
    # mentions the first member in the queue, so the bot only replies if it refuses.
    await interaction.response.defer()
    request = _moderator_request(interaction)
    client = client_of(interaction)
    try:
        await client.use_cases.start_session.execute(request)
    except DomainError as error:
        await refuse(interaction, error)
        return
    finally:
        # Even if recording the start failed, the session has started.
        client.wake_session(request.channel_id)


# --- Next: give the turn to the next member ----------------------------------


async def next_turn(interaction: discord.Interaction) -> None:
    """End the current turn and give the turn to the first member in the queue, if the member moderates the session."""
    # The card mentions the member whose turn it is, so the bot only replies if it refuses.
    await interaction.response.defer()
    request = _moderator_request(interaction)
    client = client_of(interaction)
    try:
        passed = await client.use_cases.next_turn.execute(request)
    except DomainError as error:
        await refuse(interaction, error)
        return
    client.announce(request.channel_id, turn_passed_notice(passed))


# --- Pause the session, or resume it -----------------------------------------


async def set_paused(interaction: discord.Interaction, *, paused: bool) -> None:
    """Pause or resume the session if the member moderates it. The card then shows it."""
    await interaction.response.defer()
    request = SetPausedRequest(channel_id=_channel_id(interaction), actor_id=interaction.user.id, paused=paused)
    client = client_of(interaction)
    try:
        changed = await client.use_cases.set_paused.execute(request)
    except DomainError as error:
        await refuse(interaction, error)
        return
    if not changed:
        # Clicked on a card that was out of date.
        await reply(interaction, "The session is paused already." if paused else "The session isn't paused.")
        return
    client.announce(request.channel_id, paused_notice() if paused else resumed_notice(timed_out=False))


# --- Close the queue, or reopen it -------------------------------------------


async def set_queue_open(interaction: discord.Interaction, *, queue_open: bool) -> None:
    """Close or reopen the queue if the member moderates the session. The card then shows it."""
    await interaction.response.defer()
    request = SetQueueOpenRequest(
        channel_id=_channel_id(interaction), actor_id=interaction.user.id, queue_open=queue_open
    )
    client = client_of(interaction)
    try:
        changed = await client.use_cases.set_queue_open.execute(request)
    except DomainError as error:
        await refuse(interaction, error)
        return
    if changed:
        client.announce(request.channel_id, queue_notice(queue_open))
    else:
        # Clicked on a card that was out of date.
        await reply(interaction, "The queue is open already." if queue_open else "The queue is closed already.")


# --- Add time -----------------------------------------------------------------


async def open_extend_popup(interaction: discord.Interaction) -> None:
    session = await moderated_session(interaction)
    if session is None:
        return
    if session.max_extension < MIN_EXTENSION:
        await refuse(interaction, InvalidExtension(session.max_extension))
        return
    await interaction.response.send_modal(ExtendModal(session.max_extension))


class ExtendModal(discord.ui.Modal, title="Add time to the session"):
    def __init__(self, max_extension: timedelta) -> None:
        super().__init__()
        self.extra_time: discord.ui.TextInput = discord.ui.TextInput(
            placeholder="10", min_length=1, max_length=7
        )
        self.add_item(
            discord.ui.Label(
                text="Minutes to add",
                description=f"Up to {format_duration(max_extension)} more.",
                component=self.extra_time,
            )
        )

    async def on_submit(self, interaction: discord.Interaction) -> None:
        request = ExtendSessionRequest(
            channel_id=_channel_id(interaction),
            actor_id=interaction.user.id,
            extra_time=self.extra_time.value,
        )
        client = client_of(interaction)
        try:
            session_time = await client.use_cases.extend_session.execute(request)
        except DomainError as error:
            await refuse(interaction, error)
            return
        client.wake_session(request.channel_id)
        await reply(interaction, f"Added. The session now lasts **{format_duration(session_time)}** in all.")

    async def on_error(self, interaction: discord.Interaction, error: Exception, /) -> None:
        await report_failure(interaction, error)


# --- Hand the session over ----------------------------------------------------


async def open_moderator_picker(interaction: discord.Interaction) -> None:
    if await moderated_session(interaction) is None:
        return
    await interaction.response.send_message(
        "Who should moderate this session? You'll lose the moderator's buttons.",
        view=ModeratorPicker(),
        ephemeral=True,
    )


class ModeratorPicker(discord.ui.View):
    """A member picker, shown only to the moderator, to choose who takes over."""

    def __init__(self) -> None:
        super().__init__(timeout=120)
        self._select: discord.ui.UserSelect = discord.ui.UserSelect(
            placeholder="Choose the new moderator"
        )
        self._select.callback = self._chosen
        self.add_item(self._select)

    async def _chosen(self, interaction: discord.Interaction) -> None:
        [chosen] = self._select.values
        await interaction.response.defer()
        request = TransferModeratorRequest(
            channel_id=_channel_id(interaction),
            actor_id=interaction.user.id,
            new_moderator_id=chosen.id,
        )
        client = client_of(interaction)
        try:
            await client.use_cases.transfer_moderator.execute(request)
        except DomainError as error:
            message = explain(error)
        else:
            message = f"{chosen.mention} is now the moderator."
            # The card shows it, and mentions the new moderator.
            client.announce(request.channel_id, new_moderator_notice(chosen.id, interaction.user.id))
        await interaction.edit_original_response(
            content=message, view=None, allowed_mentions=discord.AllowedMentions.none()
        )
        self.stop()

    async def on_error(
        self, interaction: discord.Interaction, error: Exception, item: discord.ui.Item[Any], /
    ) -> None:
        await report_failure(interaction, error)


# --- End the session ----------------------------------------------------------


async def end_session(interaction: discord.Interaction) -> None:
    """End the session if the member moderates it. The card then shows the summary."""
    # Acknowledge the click without a visible reply: the card changes to the
    # session's summary, so the bot only replies if it refuses.
    await interaction.response.defer()
    request = _moderator_request(interaction)
    client = client_of(interaction)
    try:
        await client.use_cases.end_session.execute(request)
    except DomainError as error:
        await refuse(interaction, error)
        return
    client.wake_session(request.channel_id)
