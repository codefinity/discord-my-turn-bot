import asyncio
import sqlite3

from bot.adapters.driven.sqlite.session_history import SqliteSessionHistory
from bot.core.domain.turn_session import EndReason
from bot.core.ports.driven.session_history import UnfinishedSession
from tests.fakes import new_session

SESSION = new_session(session_id=1234567890123456789, session_minutes=45)


def rows(path):
    with sqlite3.connect(path) as db:
        return db.execute(
            "SELECT session_id, guild_id, channel_id, started_by, total_seconds,"
            " started_at, ended_at, end_reason FROM turn_sessions"
        ).fetchall()


def test_record_start_saves_the_session_with_a_start_time_and_no_end(tmp_path):
    path = tmp_path / "bot.db"

    async def scenario():
        history = await SqliteSessionHistory.open(path)
        await history.record_start(SESSION)
        await history.close()

    asyncio.run(scenario())

    [(session_id, guild_id, channel_id, started_by, total, started_at, ended_at, reason)] = rows(path)
    assert (session_id, guild_id, channel_id, started_by, total) == (
        1234567890123456789,
        SESSION.guild_id,
        SESSION.channel_id,
        SESSION.moderator_id,
        45 * 60,
    )
    assert started_at is not None
    assert (ended_at, reason) == (None, None)


def test_record_end_records_the_end_and_its_reason_once(tmp_path):
    path = tmp_path / "bot.db"

    async def scenario():
        history = await SqliteSessionHistory.open(path)
        await history.record_start(SESSION)
        await history.record_end(SESSION.session_id, EndReason.TIME_UP)
        first = rows(path)[0][6:]
        await history.record_end(SESSION.session_id, EndReason.INTERRUPTED)
        await history.record_end(42, EndReason.TIME_UP)  # unknown: nothing happens
        await history.close()
        return first

    first = asyncio.run(scenario())

    assert first[0] is not None and first[1] == "time_up"
    assert rows(path)[0][6:] == first


def test_list_unfinished_returns_the_sessions_without_an_end(tmp_path):
    other = new_session(session_id=42, channel_id=77)

    async def scenario():
        history = await SqliteSessionHistory.open(tmp_path / "bot.db")
        await history.record_start(SESSION)
        await history.record_start(other)
        await history.record_end(SESSION.session_id, EndReason.TIME_UP)
        unfinished = await history.list_unfinished()
        await history.close()
        return unfinished

    assert asyncio.run(scenario()) == [UnfinishedSession(session_id=42, channel_id=77)]


# A session not started is never recorded, so neither is its end.
STORED_REASONS = [reason for reason in EndReason if reason is not EndReason.NOT_STARTED]


def test_every_end_reason_of_a_session_that_started_can_be_stored(tmp_path):
    async def scenario():
        history = await SqliteSessionHistory.open(tmp_path / "bot.db")
        for session_id, reason in enumerate(STORED_REASONS, start=1):
            await history.record_start(new_session(session_id=session_id))
            await history.record_end(session_id, reason)
        await history.close()

    asyncio.run(scenario())
    assert {row[7] for row in rows(tmp_path / "bot.db")} == {reason.value for reason in STORED_REASONS}


def test_opening_an_existing_database_keeps_its_rows(tmp_path):
    path = tmp_path / "bot.db"

    async def scenario():
        history = await SqliteSessionHistory.open(path)
        await history.record_start(SESSION)
        await history.close()
        history = await SqliteSessionHistory.open(path)
        await history.close()

    asyncio.run(scenario())
    assert len(rows(path)) == 1
