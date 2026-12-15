# Technologies

## Language
Python 3.14 (pinned in .python-version)

## Package and environment manager
uv

## Libraries
- discord.py: receives commands and button clicks from Discord, and posts and edits messages
- aiosqlite: async access to SQLite
- python-dotenv: loads the settings from the .env file

## Testing
pytest

## UI
A Discord slash command (`/myturn`), embeds, buttons, popups (modals) and a member picker

## Database
SQLite. It can be replaced with Postgres later by adding a new driven adapter, without changing the core (see Architecture.md).

## Configuration
A .env file holding the bot token, and optionally the path of the database file. `.env.example` lists the settings.

## Deployment
Ubuntu 20.04.6 LTS server. Its system Python is 3.8, so Python 3.14 is installed through uv (`uv python install`), not apt.
