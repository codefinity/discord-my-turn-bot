# My Turn bot for Discord

This Discord bot runs turn-taking sessions for a group in a voice channel. A member opens a session with `/myturn` and becomes its moderator. Members in the voice channel join a queue with a button, the moderator starts the session, and then gives the turn to each member in the queue, one at a time, with the **Next** button. Turns aren't timed: a turn lasts until the moderator clicks **Next** again. The session itself has a total time that counts down, and it ends when that time is up or when the moderator ends it.

It is based on the reading practice bot (`discord-reading-practice-bot`), with two changes: no timer starts for each member, and turns never change by themselves, because only the moderator hands them on.

## How it works

1. A member types **`/myturn`** in a channel: a text channel, a voice channel's text chat or a thread. A popup asks for the **total time** of the session (2 to 240 minutes; type `30`, or `1:30` for a minute and a half).
2. The bot posts the session's **card** in the channel. The member who opened it is its **moderator**. The session is for one **voice channel**: the one whose text chat the command was used in, or else the one the moderator is in (they must be in one).
3. Members in that voice channel click **Join queue**. When they are ready, the moderator clicks **Start session**: the session's total time starts **counting down** on the card, and the bot mentions the first member in the queue to tell them they're next. A session not started within 15 minutes is cancelled.
4. The moderator clicks **Next** to give the turn to the first member in the queue. The card mentions them ("it's your turn!") and shows whose turn it is. There is no timer for them.
5. Each time the moderator clicks **Next**, the current turn ends and the next member in the queue gets the turn. The bot mentions the member now first in line, so they know they're next. A member who isn't in the voice channel when **Next** comes to them is skipped.
6. When the moderator clicks **Next** and nobody is left in the queue, the current turn ends and nobody has the turn until someone joins and the moderator clicks **Next** again. The session doesn't end because the queue is empty.
7. The session ends when its total time is up, or when the moderator ends it. The card then shows a summary: why it ended, how many turns were taken and how long it lasted.

The card is always the **last message in the channel**: when someone posts below it, the bot posts it again at the bottom and deletes the old one.

## Buttons

Everyone sees every button on the card. Anyone but the moderator who clicks a moderator's button gets a refusal that only they can see.

| Button | Who | What it does |
|---|---|---|
| Join queue | Anyone in the voice channel | Joins the back of the queue. The bot says, privately, your place in it. The member whose turn it is can join again for another turn. |
| Leave queue | Anyone | Leaves the queue. |
| Close queue | Moderator | Stops anyone else from joining the queue; those in it keep their places. The button then reads **Reopen queue**. |
| Start session | Moderator | Starts the countdown, once someone is in the queue. Nobody has the turn yet. The button then gives way to **Next**. |
| Next | Moderator | Ends the current turn and gives the turn to the first member in the queue, skipping anyone not in the voice channel. With nobody in the queue, it just ends the current turn. |
| Pause | Moderator | Stops the session's countdown. The button then reads **Resume**, which carries on where it stopped; the session ends later by the length of the pause. **Next** still works during a pause. A pause ends by itself after 30 minutes. |
| Add time | Moderator | Asks how many minutes to add, before or after the start. A session lasts at most 4 hours in all. |
| Transfer moderator | Moderator | Lets the moderator choose who takes over. The card announces the new moderator. |
| End session | Moderator | Ends the session straight away, or cancels it before the start. There is no confirmation. |

## Limitations

- A channel has one session at a time.
- The bot keeps running sessions in memory. If it restarts, every running session ends, and its last card stays as it was; its buttons then say the session has ended.
- The "you're next" message is a mention on the card, not a direct message.
- In a busy channel, the card moves down at most once every 2 seconds, so it can be out of sight for that long.

## What the bot stores

The bot keeps a small SQLite database with one row for each session that started: its server, channel, the member who opened it, the time chosen, when it started and ended, and why it ended. It does not store the queue, whose turns they were, or any messages, and it doesn't read the messages members post.

## Getting started

1. [Configure](docs/Configure.md): create the bot in Discord, invite it to your server and fill in the `.env` file.
2. [Install](docs/Install.md): install the bot on your own computer and run it there.
3. [Deploy](docs/Deploy.md): run the bot as a service on an Ubuntu 20.04.6 LTS server.

## Development

The project uses [uv](https://docs.astral.sh/uv/) and Python 3.14.

```sh
uv sync          # install Python 3.14 if needed, and the dependencies
uv run pytest    # run the tests (they don't connect to Discord or wait for timers)
uv run main.py   # run the bot (needs a .env file)
```

These documents describe the design:

- [Features](docs/Features.md): what the bot does, the decisions taken, and the questions still open.
- [Architecture](docs/Architecture.md): the hexagonal design that the code follows.
- [Technology](docs/Technology.md): the libraries and tools used.
