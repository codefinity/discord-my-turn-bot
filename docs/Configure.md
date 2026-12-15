# Configure

This guide covers everything the bot needs before it can run: you create the bot in Discord, invite it to your server and fill in the `.env` file. Then follow [Install](Install.md) to run the bot on your computer, or [Deploy](Deploy.md) to run it on a server.

## 1. Create the bot in Discord

1. Open the [Discord Developer Portal](https://discord.com/developers/applications) and sign in.
2. Click **New Application** and give it a name. Members will see this name on the bot. Click **Create**.
3. On the **General Information** page, copy the **Application ID**. You need it for the invite link in step 2.
4. On the **Bot** page, click **Reset Token** and copy the token. This is your `DISCORD_TOKEN`.
   - Discord shows the token only once. If you lose it, reset it again. The old token then stops working.
   - Anyone who has the token can control the bot, so keep it private. Never commit it to git; the project's `.gitignore` already excludes `.env`.
5. On the same page, leave the three **Privileged Gateway Intents** turned off. The bot doesn't need them: it notices when members post in a session's channel, to keep the session's card at the bottom, but it doesn't read what they write; and it sees who is in which voice channel, which needs no privileged intent.

## 2. Invite the bot to your server

You need the **Manage Server** permission on the server.

Open this link, with your Application ID in place of `APPLICATION_ID`:

```
https://discord.com/oauth2/authorize?client_id=APPLICATION_ID&scope=bot+applications.commands&permissions=274877926400
```

Choose your server, leave every permission ticked, and click **Authorize**. To use the bot in several servers, open the link once for each.

The link adds the `/myturn` command (the `applications.commands` scope) and grants exactly these permissions. If you build the link yourself under **OAuth2 > URL Generator**, tick the `bot` and `applications.commands` scopes and these permissions:

| Permission | What the bot uses it for |
|---|---|
| View Channels | Seeing the channels where sessions run, noticing new messages there, and seeing who is in the voice channels |
| Send Messages | Posting the session's card, which mentions whose turn it is, who is next, and a new moderator |
| Send Messages in Threads | The same, for sessions run in a thread |
| Embed Links | Formatting the card and its timers as an embed |

The bot only edits and deletes its own messages, which needs no extra permission. It doesn't need **Administrator**, so don't give it that.

### Where sessions can run

A session runs in the channel where `/myturn` is used: a text channel, a voice channel's text chat, or a thread. In a channel with its own permission settings, make sure the bot's role can view the channel, send messages and embed links there. If it can't, `/myturn` tells the member which permissions are missing.

Each session is for the members of one voice channel. The bot must be able to view that voice channel, or it can't see who is in it: members would be refused when they join, and skipped when the moderator's **Next** comes to them. The bot doesn't need to connect to the voice channel.

### Who can start sessions

By default, every member can use `/myturn`. To limit it to some roles or channels, open **Server Settings > Integrations**, choose the bot, and set the command's permissions.

## 3. Fill in the .env file

The bot reads its settings from a file named `.env` in the folder it is started from. In the bot's folder, copy `.env.example` to `.env` and fill in the values:

| Setting | Required | What it is |
|---|---|---|
| `DISCORD_TOKEN` | Yes | The token from step 1. |
| `DATABASE_PATH` | No | Where the bot keeps its SQLite database file. The default is `bot.db` in the folder the bot is started from. The bot creates the file, but the folder must already exist. |

For example:

```sh
DISCORD_TOKEN=your-bot-token
DATABASE_PATH=/opt/myturnbot/bot.db
```

- Keep `.env` private, because it holds the token. On Linux, run `chmod 600 .env`.
- If a setting is also set as an environment variable, the environment variable wins over `.env`.
- Restart the bot after you change `.env`.

## 4. Check the settings

When the bot starts, it checks the settings and stops if one is wrong:

| Message | What to do |
|---|---|
| `DISCORD_TOKEN is not set. Add the bot's token to the .env file.` | Add the token. Check that the file is named `.env` and is in the folder you start the bot from. |
| `Improper token has been passed.` | The token is wrong, or it was reset. Copy a new one from the **Bot** page. |

Once connected, the bot logs `Registered the commands /myturn` and `Connected as <bot name>, in <n> servers`. Discord may take a few minutes to show a new command in the command list the first time; restarting your Discord app makes it appear sooner.

## Fixed settings

These are set in code, in `bot/core/domain/turn_session.py`, not in `.env`:

| Setting | Value |
|---|---|
| `START_TIME_LIMIT` | a session not started within 15 minutes is cancelled |
| `MAX_PAUSE_TIME` | a pause lasts at most 30 minutes, then the session resumes by itself |
| `MIN_SESSION_TIME`, `MAX_SESSION_TIME` | a session lasts 2 minutes to 4 hours, extensions included |
| `MIN_EXTENSION` | at least 1 minute is added at a time |

Turns have no setting: they aren't timed, and change only when the moderator clicks **Next**.

And in the Discord adapter: `REPOST_INTERVAL` in `bot/adapters/driving/discord/session_runner.py`, the card moves back to the bottom of the channel at most once every 2 seconds; `COUNTDOWN_STEP` in `bot/adapters/driving/discord/ui/session_panel.py`, the session's countdown is redrawn every 5 seconds.
