# Architecture to be followed

## Hexagonal Architecture

The core holds the business logic and defines ports (interfaces) for everything it needs from outside. Adapters connect the core to the outside world:

```
Discord -> Driving adapters -> Core -> Driven adapters -> Discord, database, memory, clock
```

The core never imports `discord` or a database driver. `tests/test_architecture.py` checks this.

## Driving Adapters

All input comes from Discord, through discord.py. There is no REST API. If something outside Discord ever needs to drive the bot, add a new driving adapter; the core does not change.

Discord adapter (`adapters/driving/discord/`), which calls the core only through driving ports:
- `client.py`: the client. It registers `/myturn` and the card's persistent buttons, records the end of interrupted sessions when it connects (`on_ready`), aborts the session of a channel or thread that is deleted, and tells a session's runner when someone else posts in its channel (`on_message`; only the message's ID is used). It uses the `guilds`, `guild_messages` and `voice_states` intents, none of them privileged.
- `session_runner.py`: one runner per running session, which owns the asyncio task that moves the session along (see Timers).
- UI (`ui/`), one module per feature group, kept apart from the event handlers: `open_session.py` (the command and its popup), `session_panel.py` (the card, its buttons and the summary), `notices.py` (the line above the card: whose turn it is, who is next, skipped members, a pause or resume, the queue closed or reopened, a new moderator), `moderator_controls.py` (the Start session, Next, Pause/Resume and Close/Reopen queue buttons, the moderator's popup and member picker), `messages.py` (replies; `explain()` maps every `DomainError` to text).

## Core

- `domain/`: the `TurnSession` entity and its rules (`turn_session.py`), and the errors (`errors.py`). The entity never reads the clock: every rule that depends on time takes `now`.
- `ports/`: the interfaces that the core defines. Every method is async, because discord.py runs on asyncio and a blocking call would stall every other event.
  - `driving/`: what the core offers to driving adapters, one port per use case with its request type, split into commands and queries.
    - `commands/`: `turn_session.py` (open, join, leave), `moderator_controls.py` (start, next turn, pause or resume, close or reopen the queue, transfer, extend, end), `housekeeping.py` (advance, abort, end interrupted sessions).
    - `queries/`: `turn_session.py` (the card's view, and the moderator's popups).
  - `driven/`: what the core needs from outside.
    - `ActiveSessions`: the sessions running now, with their queues and turns.
    - `SessionHistory`: the record of the sessions that started: when, when they ended, why.
    - `MemberDirectory`: whether a member is in the server, and whether they are a bot.
    - `VoicePresence`: which voice channel a member is in, and who is in a voice channel.
    - `Clock`: the current time.
- `use_cases/`: one folder per use case, split like the driving ports. `session_access.py` holds the session and moderator checks they share.

Moderator-only use cases take the ID of the member who acted, load the session, and refuse if that member is not its moderator. Everyone can click every button on the card, so hiding buttons would not count as a check (the card hides Start session once the session has started, but only to keep it tidy).

## Commands and Queries

A light form of CQRS: use cases that change something (commands) are kept apart from those that only read (queries). There is no read database, no events bus and no command bus; the `UseCases` container given to the Discord client plays the part of a bus.

- Commands change the sessions or their history, and return at most what the reply needs: `JoinQueue` the member's place, `NextTurn` whose turn ended, whose it is now and who was skipped (`TurnPassed`), `ExtendSession` the session's new total time, `AdvanceSession` what members must be told (`SessionProgress`).
- Queries never change anything, and return read models (frozen dataclasses defined with their port): `GetSession` returns the `SessionView` the card draws; `GetModeratedSession` refuses anyone but the moderator before a popup opens, and gives the popup what it shows.

## Turns

Turns are not timed and never change by themselves. Only the moderator's **Next** (`NextTurn`) changes whose turn it is: it reads who is in the voice channel (`VoicePresence`), and `TurnSession.next_turn(in_voice)` ends the current turn, skips the members first in the queue who are not in the voice channel, and gives the turn to the first one left (or to nobody, if nobody is left). It refuses before the start (`NotStartedYet`) and when there is nothing to do (`QueueIsEmpty`). The Discord side then shows a notice built from the `TurnPassed` it returns.

## Timers

The core decides what happens when; the Discord client only keeps time. With untimed turns, only the session itself has times.

- `OpenSession` creates the session for one voice channel (the channel itself if it is a voice channel, else the moderator's), waiting: nothing is due but its cancellation, 15 minutes later, if the moderator never starts it. `StartSession` (the moderator's **Start session**) sets `started_at`, from which the total time counts down. Nobody has the turn until `NextTurn`.
- `TurnSession.advance(now)`, before the start, only cancels the session once its 15 minutes are over. After it, `advance` resumes a pause that has lasted `MAX_PAUSE_TIME` (`PauseTimedOut`), ends the session once its time is up (never during a pause), and tells the member first in the queue that they're next (`MemberWarned`), once, unless they have the turn. `warned_id` remembers who was told; `leave` and `next_turn` clear it, so the new first member is told.
- `TurnSession.next_due(now)` says when `advance` must run next: the cancellation time before the start, the end of a pause while paused, and otherwise the session's end. Everything else happens because a command changed the session, and the runner is woken then.
- A pause (`SetPaused`) freezes the session's countdown: while `paused_at` is set, `ends_at` is as if the session resumed at `paused_at`, and resuming adds the pause's length to `paused_for`, which moves the end later. Turns and **Next** carry on during a pause.
- `AdvanceSession` runs `advance` with the `Clock`'s time, saves the session, and returns the events and `next_due`. Once the session has ended (by its time or because the moderator ended it), it removes it, records its end, and returns how it ended.
- `SessionRunner` (Discord side) sleeps until `next_due`, the next 5-second redraw of the countdown, the next time it may move the card down, or a wake-up, whichever comes first; then it runs `AdvanceSession` and shows the result. It is the only code that posts or edits the card, so two never race. `EndSession` therefore only marks the session ended; the runner's next step shows the summary.

## Keeping the Card at the Bottom

The card is the session's only message, and it stays the last one in the channel:

- The events `AdvanceSession` returns, and what a button announces (`client.announce`: the turn passed with **Next**, a pause, the queue closed, a new moderator), become a `Notice`: the line of text above the card, and the members it mentions. Editing a message notifies nobody, so a notice that mentions someone makes the runner post the card again (send the new one, then delete the old one). Two notices at once are joined, so nobody misses a mention: after **Next**, the turn's notice and the "you're next" from the following `advance` are posted together. A notice that arrives while the card is being sent is posted next, with only the mentions not yet made.
- `on_message` tells the runner the ID of every message someone else posts in the channel. Discord's IDs grow with time, so a greater ID than the card's means the card is buried; the runner then posts it again, with the same line but no mention, at most once every `REPOST_INTERVAL` (2 seconds).
- Otherwise the runner edits the card in place, only when what it shows has changed.
- At the end, the card turns into the summary; if it is buried, the summary is posted at the bottom and the card deleted.

## Driven Adapters

- Discord adapter (`adapters/driven/discord/`): `DiscordMemberDirectory` implements `MemberDirectory`, and `DiscordVoicePresence` implements `VoicePresence` from discord.py's cache of voice states. It is kept apart from the driving adapter, even though both use discord.py.
- SQLite adapter (`adapters/driven/sqlite/`): `SqliteSessionHistory` implements `SessionHistory` with aiosqlite, and owns the schema (`dbscript.sql`). It must be replaceable with a Postgres adapter without any change to the core.
- Memory adapter (`adapters/driven/memory/`): `InMemoryActiveSessions` implements `ActiveSessions`.
- System adapter (`adapters/driven/system/`): `SystemClock` implements `Clock`.

## Composition Root

`main.py` reads `.env`, builds the adapters, passes them to the use cases and starts the bot. It is the only file that imports use case classes, and the only one that knows SQLite is in use.

## Data Ownership

- Running sessions (queue, whose turn it is, moderator, end time) live in memory only. The timers that move them along live in the Discord client, so a restart would stop them anyway; storing them would only leave sessions nobody runs.
- The database records each session that started: where it ran, who opened it, the time chosen (with time added before the start), when it started and ended, and why it ended. Rows are kept after a session ends. A session cancelled before it started is not recorded; its end reason `not_started` is never stored.
- Discord owns messages, members and channels. The bot does not copy them.

## Keeping Memory and the Database in Step

- `OpenSession` adds the session to memory only. `StartSession` starts it and saves it, then records its start. If recording fails, the session still runs (the moderator sees an error), and its end is then not recorded either, because `record_end` ignores unknown sessions.
- When the bot connects (`on_ready`), `EndInterruptedSessions` records the end of every session in the history that is not running in memory (reason `interrupted`). It leaves running sessions alone, because Discord also reconnects without a restart.
- When a channel or thread is deleted, or the bot can no longer post the card, `AbortSession` ends the session at once (reason `interrupted`).

## Folder Layout

```
bot/
  core/
    domain/         # TurnSession and its rules, errors
    ports/
      driving/
        commands/   # turn_session.py, moderator_controls.py, housekeeping.py
        queries/    # turn_session.py
      driven/       # ActiveSessions, SessionHistory, MemberDirectory, VoicePresence, Clock
    use_cases/      # session_access.py, shared by use cases
      commands/     # one folder per command
      queries/      # one folder per query
  adapters/
    driving/
      discord/      # client, session runner, and the UseCases the client is given
        ui/         # open_session.py, session_panel.py, notices.py, moderator_controls.py, messages.py
    driven/
      discord/      # MemberDirectory and VoicePresence implementations
      sqlite/       # SessionHistory implementation, dbscript.sql
      memory/       # ActiveSessions implementation
      system/       # Clock implementation
main.py             # composition root
```

## Database

SQLite. Postgres later, through a new driven adapter.
