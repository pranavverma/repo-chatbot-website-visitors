"""
Tests for session management — no LLM calls, no external services.
"""

import asyncio
import time

import pytest

from src.sessions.manager import Session, SessionManager


@pytest.fixture
def mgr():
    return SessionManager(ttl_minutes=1)


class TestSession:
    def test_add_message(self):
        s = Session(id="x", visitor_id="v1", page_url="http://test.com/")
        s.add_message("user", "hello")
        s.add_message("assistant", "hi there")
        assert len(s.messages) == 2
        assert s.messages[0].role == "user"

    def test_context_window_limits_messages(self):
        s = Session(id="x", visitor_id="v1", page_url="http://test.com/")
        for i in range(30):
            s.add_message("user" if i % 2 == 0 else "assistant", f"msg {i}")
        window = s.context_window(max_messages=10)
        assert len(window) == 10

    def test_is_expired(self):
        s = Session(id="x", visitor_id="v1", page_url="http://test.com/")
        s.last_active = time.time() - 200  # 200 seconds ago
        assert s.is_expired(ttl_seconds=120) is True
        assert s.is_expired(ttl_seconds=300) is False


class TestSessionManager:
    @pytest.mark.asyncio
    async def test_create_returns_session(self, mgr):
        s = await mgr.create("v1", "http://test.com/")
        assert s.id is not None
        assert mgr.active_count == 1

    @pytest.mark.asyncio
    async def test_get_existing_session(self, mgr):
        s = await mgr.create("v1", "http://test.com/")
        found = await mgr.get(s.id)
        assert found is not None
        assert found.id == s.id

    @pytest.mark.asyncio
    async def test_get_unknown_session_returns_none(self, mgr):
        result = await mgr.get("nonexistent-id")
        assert result is None

    @pytest.mark.asyncio
    async def test_get_or_create_resumes_existing(self, mgr):
        s = await mgr.create("v1", "http://test.com/")
        resumed = await mgr.get_or_create(s.id, "v1", "http://test.com/")
        assert resumed.id == s.id
        assert mgr.active_count == 1

    @pytest.mark.asyncio
    async def test_close_removes_session(self, mgr):
        s = await mgr.create("v1", "http://test.com/")
        await mgr.close(s.id)
        assert mgr.active_count == 0

    @pytest.mark.asyncio
    async def test_evict_expired(self):
        mgr = SessionManager(ttl_minutes=0)  # 0 min TTL → all sessions expire instantly
        await mgr.create("v1", "http://test.com/")
        await mgr.create("v2", "http://test.com/about")
        # Force expiry
        for s in mgr.all_sessions():
            s.last_active = time.time() - 999
        evicted = await mgr.evict_expired()
        assert evicted == 2
        assert mgr.active_count == 0
