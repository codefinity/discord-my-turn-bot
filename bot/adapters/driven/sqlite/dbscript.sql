-- Database schema for the My Turn bot (SQLite).
--
-- Running this script again is harmless: every statement uses IF NOT EXISTS,
-- so the bot can run it each time it starts.
--
-- Discord IDs (snowflakes) are stored as BIGINT. They fit in a signed 64-bit
-- integer, which is what both SQLite and Postgres use for BIGINT.
--
-- The statements are written so that Postgres also accepts them, to make a
-- Postgres adapter easier to add.

-- One row for each session that started; a session cancelled before its
-- moderator started it has no row. The row is kept after the session ends, as
-- a record of when it ran: ended_at is NULL while it runs, and is set when it
-- ends. Queries for running sessions must therefore filter on ended_at IS NULL.
--
-- The queue and the turns are not stored: they live in memory, with the timers
-- that drive them (see docs/Architecture.md).
CREATE TABLE IF NOT EXISTS turn_sessions (
    -- The ID of the interaction that opened the session. NOT NULL is
    -- required: SQLite otherwise accepts NULL in a primary key that is not
    -- declared exactly as INTEGER PRIMARY KEY.
    session_id     BIGINT    NOT NULL PRIMARY KEY,
    guild_id       BIGINT    NOT NULL,                          -- Discord server ID
    channel_id     BIGINT    NOT NULL,                          -- where the session ran
    started_by     BIGINT    NOT NULL,                          -- its moderator when it started
    -- The session's time when it started, extensions made before then
    -- included. Later extensions are not added: ended_at shows when the
    -- session really ended.
    total_seconds  INTEGER   NOT NULL CHECK (total_seconds > 0),
    started_at     TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,  -- UTC
    -- UTC, when the session ended; NULL while it runs. Set it with
    -- CURRENT_TIMESTAMP in the UPDATE so it has the same format as started_at:
    -- SQLite stores both as text and compares them as text.
    ended_at       TIMESTAMP,
    end_reason     TEXT CHECK (end_reason IN ('time_up', 'ended_by_moderator', 'interrupted')),
    CHECK ((ended_at IS NULL) = (end_reason IS NULL)),
    CHECK (ended_at IS NULL OR ended_at >= started_at)
);

-- Lets the bot find the sessions whose end is not recorded, when it starts. It
-- covers only those, so it stays small however many ended sessions pile up.
CREATE INDEX IF NOT EXISTS ix_turn_sessions_unfinished
    ON turn_sessions (session_id)
    WHERE ended_at IS NULL;
