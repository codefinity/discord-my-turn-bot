"""Records sessions in SQLite (driven adapter for the SessionHistory port)."""

from pathlib import Path
from typing import Self

import aiosqlite

from bot.core.domain.turn_session import EndReason, TurnSession
from bot.core.ports.driven.session_history import SessionHistory, UnfinishedSession

SCHEMA_PATH = Path(__file__).with_name("dbscript.sql")


class SqliteSessionHistory(SessionHistory):
    def __init__(self, connection: aiosqlite.Connection) -> None:
        self._db = connection

    @classmethod
    async def open(cls, path: Path | str) -> Self:
        """Open the database file, creating it and its tables if they don't exist."""
        connection = await aiosqlite.connect(path)
        try:
            await connection.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
        except BaseException:
            await connection.close()
            raise
        return cls(connection)

    async def close(self) -> None:
        await self._db.close()

    async def record_start(self, session: TurnSession) -> None:
        # started_at is filled in by the database default.
        await self._db.execute(
            "INSERT INTO turn_sessions (session_id, guild_id, channel_id, started_by, total_seconds)"
            " VALUES (?, ?, ?, ?, ?)",
            (
                session.session_id,
                session.guild_id,
                session.channel_id,
                session.moderator_id,
                round(session.session_time.total_seconds()),
            ),
        )
        await self._db.commit()

    async def record_end(self, session_id: int, reason: EndReason) -> None:
        # CURRENT_TIMESTAMP gives ended_at the same text format as started_at,
        # which the CHECK in dbscript.sql relies on to compare them.
        await self._db.execute(
            "UPDATE turn_sessions SET ended_at = CURRENT_TIMESTAMP, end_reason = ?"
            " WHERE session_id = ? AND ended_at IS NULL",
            (reason.value, session_id),
        )
        await self._db.commit()

    async def list_unfinished(self) -> list[UnfinishedSession]:
        async with self._db.execute(
            "SELECT session_id, channel_id FROM turn_sessions WHERE ended_at IS NULL"
        ) as cursor:
            rows = await cursor.fetchall()
        return [UnfinishedSession(session_id=row[0], channel_id=row[1]) for row in rows]
