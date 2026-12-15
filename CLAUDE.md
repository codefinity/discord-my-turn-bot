# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project status

A Discord bot, written in Python, where a moderator gives the turn to each member of a queue, one at a time, with a **Next** button. It is a copy of the sibling project `discord-reading-practice-bot` with two changes: no timer starts for each member, and turns change only when the moderator clicks Next. Everything else (the session's countdown, pause, close queue, add time, transfer, the card kept at the bottom, the voice channel rules) works as there. All the features in `docs/Features.md` are built and tested, but the bot has not yet been run against a live Discord server. Read the specification in `docs/` before you design anything:

- `docs/Features.md`: the behaviour the bot must have, what changed from the reading practice bot, the decisions taken without the user, and the open questions.
- `docs/Architecture.md`: the hexagonal design you must follow, including how turns and timers work.
- `docs/Technology.md`: the stack (Python, discord.py, aiosqlite, SQLite, python-dotenv, pytest).
- `docs/Documents.md`: the user docs required: `README.md`, `docs/Configure.md`, `docs/Install.md`, `docs/Deploy.md` (systemd on Ubuntu 20.04.6). Keep them in step when behaviour, settings or permissions change. The invite link in Configure.md encodes the permissions as the integer 274877926400 (View Channels, Send Messages, Send Messages in Threads, Embed Links).

## Commands

The project is managed with **uv**. Python 3.14 is pinned in `.python-version`.

```sh
uv sync                                  # create .venv and install dependencies
uv run main.py                           # run the bot (needs a .env file; see .env.example)
uv run pytest                            # run all tests
uv run pytest tests/test_timeline.py     # run one test file
uv run pytest -k "next_turn"             # run tests whose names match
```

No linter or formatter is configured.

## Code layout

```
bot/core/domain/                 turn_session.py (TurnSession entity, next_turn, timeline rules, durations, constants), errors.py
bot/core/ports/driving/commands/ turn_session.py (open, join, leave), moderator_controls.py (start, next turn, pause/resume, close/reopen queue,
                                 transfer, extend, end), housekeeping.py (advance, abort, end interrupted sessions)
bot/core/ports/driving/queries/  turn_session.py: GetSession (SessionView), GetModeratedSession
bot/core/ports/driven/           ActiveSessions, SessionHistory, MemberDirectory, VoicePresence, Clock
bot/core/use_cases/              one folder per command or query; session_access.py (require_session, require_moderator)
bot/adapters/driving/discord/    client.py (events, /myturn registration), session_runner.py (one task per session),
                                 use_cases.py (UseCases container)
bot/adapters/driving/discord/ui/ open_session.py, session_panel.py (the card), notices.py (text above the card), moderator_controls.py,
                                 messages.py (explain() for every DomainError)
bot/adapters/driven/             discord/member_directory.py + voice_presence.py, sqlite/session_history.py + dbscript.sql,
                                 memory/active_sessions.py, system/clock.py
main.py                          composition root: reads .env, build_use_cases(), starts the client
tests/                           fakes.py + conftest.py (fake driven ports, a `use_cases` fixture; everyone is in VOICE_ID); one file per feature group;
                                 test_session_runner.py drives the runner step by step with a fake channel
```

A new use case needs a driving port, an implementation folder, a field in `UseCases`, wiring in `main.build_use_cases` and in `tests/conftest.py`, and its `DomainError` types in `domain/errors.py` with a message in `ui/messages.explain`.

## Architecture rules that are easy to break

- **The core stays pure**: `bot/core/` imports no `discord`, `sqlite3`, `aiosqlite` or adapter. Driving adapters import ports, request types and read models, never use case classes or driven adapters. `tests/test_architecture.py` enforces both.
- **Turns are untimed and moderator-driven.** Only `TurnSession.next_turn(in_voice)` (the `NextTurn` use case, the moderator's **Next**) changes `current_id`: it ends the current turn, skips members first in the queue who aren't in the voice channel, and gives the turn to the first one left, or to nobody. Never add anything to `advance` that ends or starts a turn by itself. `NextTurn` is moderator-only, even for the member whose turn it is.
- **Time logic lives in the core.** `TurnSession.advance(now)` and `next_due(now)` decide what time decides: cancelling a session not started within `START_TIME_LIMIT`, resuming a pause after `MAX_PAUSE_TIME` (`PauseTimedOut`), ending the session when its time is up (`TIME_UP`, never during a pause), and telling the member first in the queue they're next (`MemberWarned`, once, tracked in `warned_id`; `leave` and `next_turn` clear it). A session is opened (`OpenSession`, waiting, `started_at` None) and then started by its moderator (`StartSession`, refused with an empty queue); nobody has the turn until the first Next. The entity never reads the clock; use cases ask the `Clock` port. The Discord side only sleeps until `next_due` (plus `DUE_SLACK`) or the next 5-second countdown redraw.
- **Pausing freezes only the countdown.** While `paused_at` is set, `ends_at` is as if the session resumed at `paused_at`, and `advance` won't end it; `_resume` adds the pause to `paused_for`. Next and the "you're next" mentions carry on during a pause. A pause ends by itself after `MAX_PAUSE_TIME`.
- **Voice channel rules live in the core.** A session has a fixed `voice_channel_id` (the channel itself if opened in a voice channel's chat, else the moderator's at opening; `ModeratorNotInVoice` otherwise). `join` refuses members not in it; `next_turn(in_voice)` skips absent members. Use cases get presence from the `VoicePresence` port and reload the session after the lookup.
- **The runner is the only writer of the card.** Buttons change the session through a command, then call `client.wake_session(channel_id)` (or `client.announce(channel_id, notice)` for a notice that must mention someone, such as Next's `turn_passed_notice`). `EndSession` only marks the session ended (and records it); the runner's next `AdvanceSession` reports `ended`, removes the session, and the runner shows the summary.
- **Moderator checks live in the use cases** (`require_moderator`), because everyone can click every button.
- **Use cases load, mutate and save.** The fake `ActiveSessions` keeps deep copies, so a use case that forgets `save` fails its tests. Do any slow await (such as a member or voice lookup) before loading the session, or load it again after (see `TransferModerator`, `NextTurn`), so a session that ended meanwhile is not saved back.
- **Running sessions live in memory only**, with the timers. The database (`turn_sessions`) is a record. `EndInterruptedSessions` (on every `on_ready`) records the end of rows whose session isn't running; it must leave running sessions alone, because Discord reconnects without restarting.
- **The card stays the last message in the channel.** `on_message` passes other members' message IDs to the runner, which posts the card again (send, then delete the old one) when a later ID exists, at most every `REPOST_INTERVAL`. What the bot tells members (`ui/notices.py`) is the card's content, never a separate message; a notice with mentions forces a new post, because edits notify nobody. A notice added while a post is in flight stays unposted, and is posted next with only the mentions not yet made (`_post`).
- **No session without a card**: if the card can't be posted at the start, the modal handler aborts the session; if a later post fails with Forbidden/NotFound, the runner aborts it.

## discord.py details that matter here

- The card (`SessionPanelView`, custom IDs `myturn:<action>`) is a persistent view registered in `setup_hook` with every button; its buttons act on `interaction.channel_id`. `send_panel` stops the copy it sends.
- Interaction tokens expire after 15 minutes, so the card is a normal channel message (`channel.send`), never an interaction response; that is why the modal replies ephemerally and posts the card separately.
- The client uses the `guilds`, `guild_messages` and `voice_states` intents (no privileged intent: it never reads message content) and `max_messages=None`. `DiscordVoicePresence` reads `channel.voice_states`, which the voice_states intent keeps current.
- `SessionPanelView()` (every button, rows left to discord.py) is the copy registered in `setup_hook`. Cards are posted with `SessionPanelView(CardButtons.of(view))`, which keeps the buttons for the session's state (Start session, or Next and Pause/Resume; Close queue, or Reopen queue with Join queue disabled) and sets their rows itself: the decorators set no `row`, because a Discord row holds 5 buttons and the registered view has 11. The second row holds 5 buttons once the session has started: Next, Pause/Resume, Add time, Transfer moderator, End session. The runner posts the card again whenever `CardButtons.of(view)` changes.
- `DiscordMemberDirectory` falls back to `guild.fetch_member`, because members are not cached without the members intent.
- `setup_hook` syncs the command tree globally on every start.
- Put `TextInput`s in a modal inside `discord.ui.Label`; a `TextInput`'s own `label` is deprecated since discord.py 2.6.
- mypy reports `override` on the modals' `on_error` and `method-assign` on `select.callback`: both are the documented discord.py patterns, as in the sibling projects.

## Database schema

`bot/adapters/driven/sqlite/dbscript.sql`, run on every start (`IF NOT EXISTS` throughout, SQL that Postgres also accepts). One table, `turn_sessions`: one row per session, kept after it ends; `ended_at` and `end_reason` are NULL while it runs. Only started sessions get a row (the CHECK on `end_reason` allows `time_up`, `ended_by_moderator` and `interrupted`; `not_started` is never written). `total_seconds` is the session's time when it started, with time added before the start; later extensions are not added.

## Configuration and deployment

- `.env` (ignored by git): `DISCORD_TOKEN`, optionally `DATABASE_PATH` (default `bot.db`). This bot needs its own Discord application and token, separate from the reading practice bot's.
- The deployment target is Ubuntu 20.04.6 LTS, whose Python is 3.8: provision Python through `uv python install`, not apt. The service is `myturnbot`, under `/opt/myturnbot`.
