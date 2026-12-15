import asyncio

import pytest

from bot.adapters.driven.memory.active_sessions import InMemoryActiveSessions
from bot.core.domain.errors import SessionAlreadyRunning
from tests.fakes import CHANNEL_ID, SESSION_ID, new_session


def test_add_get_and_remove():
    async def scenario():
        sessions = InMemoryActiveSessions()
        session = new_session()
        await sessions.add(session)
        found = await sessions.get(CHANNEL_ID)
        await sessions.remove(CHANNEL_ID)
        await sessions.remove(CHANNEL_ID)  # harmless
        return session, found, await sessions.get(CHANNEL_ID)

    session, found, after = asyncio.run(scenario())
    assert found is session
    assert after is None


def test_a_channel_has_one_session_at_a_time():
    async def scenario():
        sessions = InMemoryActiveSessions()
        await sessions.add(new_session())
        await sessions.add(new_session(session_id=SESSION_ID + 1))

    with pytest.raises(SessionAlreadyRunning):
        asyncio.run(scenario())


def test_save_does_not_bring_back_a_removed_session_or_replace_a_newer_one():
    async def scenario():
        sessions = InMemoryActiveSessions()
        old = new_session()
        await sessions.add(old)
        await sessions.remove(CHANNEL_ID)
        await sessions.save(old)
        after_remove = await sessions.get(CHANNEL_ID)
        newer = new_session(session_id=SESSION_ID + 1)
        await sessions.add(newer)
        await sessions.save(old)
        return after_remove, newer, await sessions.get(CHANNEL_ID)

    after_remove, newer, found = asyncio.run(scenario())
    assert after_remove is None
    assert found is newer
