"""
Tests for ChatEngine and AnalyticsTracker — no real LLM calls.
"""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.analytics.tracker import AnalyticsTracker
from src.sessions.manager import Session

BASE_CFG = {
    "openai": {
        "model": "gpt-4o-mini",
        "temperature": 0.7,
        "max_tokens": 512,
        "system_prompt": "You are a helpful assistant.",
    },
    "session": {"max_history_messages": 20},
    "analytics": {"log_messages": False},
}


class TestChatEngine:
    def _make_session(self):
        return Session(id="test-session", visitor_id="v1", page_url="http://test.com/")

    @patch("src.chat.engine.AsyncOpenAI")
    def test_reply_adds_messages_to_session(self, mock_openai_cls):
        from src.chat.engine import ChatEngine
        import asyncio

        # Mock the OpenAI response
        mock_client = MagicMock()
        mock_choice = MagicMock()
        mock_choice.message.content = "Hello! I am happy to help."
        mock_response = MagicMock()
        mock_response.choices = [mock_choice]
        mock_client.chat.completions.create = AsyncMock(return_value=mock_response)
        mock_openai_cls.return_value = mock_client

        engine = ChatEngine(BASE_CFG)
        session = self._make_session()

        reply = asyncio.get_event_loop().run_until_complete(
            engine.reply(session, "Hello there!")
        )

        assert reply == "Hello! I am happy to help."
        assert len(session.messages) == 2
        assert session.messages[0].role == "user"
        assert session.messages[1].role == "assistant"


class TestAnalyticsTracker:
    def test_summary_counts_sessions(self):
        tracker = AnalyticsTracker()
        tracker.track_session_start("s1", "v1", "http://test.com/", {})
        tracker.track_session_start("s2", "v2", "http://test.com/about", {})
        summary = tracker.get_summary()
        assert summary["total_sessions"] == 2

    def test_summary_counts_messages(self):
        tracker = AnalyticsTracker()
        tracker.track_session_start("s1", "v1", "/", {})
        tracker.track_message("s1", "v1", "/", "user", 50)
        tracker.track_message("s1", "v1", "/", "assistant", 120)
        summary = tracker.get_summary()
        assert summary["total_messages"] == 2
        assert summary["user_messages"] == 1

    def test_top_pages(self):
        tracker = AnalyticsTracker()
        for i in range(5):
            tracker.track_session_start(f"s{i}", f"v{i}", "/home", {})
        for i in range(2):
            tracker.track_session_start(f"s{i+10}", f"v{i+10}", "/about", {})
        summary = tracker.get_summary()
        pages = dict(summary["top_pages"])
        assert pages["/home"] == 5
        assert pages["/about"] == 2
