import logging
import time
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)


@dataclass
class ConversationEvent:
    event_type: str        # "session_start" | "message" | "session_end"
    session_id: str
    visitor_id: str
    page_url: str
    timestamp: float = field(default_factory=time.time)
    extra: dict = field(default_factory=dict)


class AnalyticsTracker:
    """
    Lightweight in-memory analytics collector.

    In a production deployment, replace the in-memory list with writes to
    ClickHouse, BigQuery, or an analytics event bus (Segment, Mixpanel, etc.).
    """

    def __init__(self, log_messages: bool = False):
        self._events: list[ConversationEvent] = []
        self._log_messages = log_messages

    def track_session_start(self, session_id: str, visitor_id: str, page_url: str, metadata: dict) -> None:
        self._record(ConversationEvent(
            event_type="session_start",
            session_id=session_id,
            visitor_id=visitor_id,
            page_url=page_url,
            extra={"metadata": metadata},
        ))

    def track_message(self, session_id: str, visitor_id: str, page_url: str, role: str, char_count: int) -> None:
        extra = {"role": role, "char_count": char_count}
        # Only log content if explicitly enabled (privacy consideration)
        self._record(ConversationEvent(
            event_type="message",
            session_id=session_id,
            visitor_id=visitor_id,
            page_url=page_url,
            extra=extra,
        ))

    def track_session_end(self, session_id: str, visitor_id: str, page_url: str, message_count: int) -> None:
        self._record(ConversationEvent(
            event_type="session_end",
            session_id=session_id,
            visitor_id=visitor_id,
            page_url=page_url,
            extra={"message_count": message_count},
        ))

    def get_summary(self) -> dict:
        """Return aggregate stats for the /analytics/summary endpoint."""
        sessions = {e.session_id for e in self._events if e.event_type == "session_start"}
        messages = [e for e in self._events if e.event_type == "message"]
        user_msgs = [e for e in messages if e.extra.get("role") == "user"]

        page_counts: dict[str, int] = {}
        for e in self._events:
            if e.event_type == "session_start":
                page_counts[e.page_url] = page_counts.get(e.page_url, 0) + 1

        return {
            "total_sessions": len(sessions),
            "total_messages": len(messages),
            "user_messages": len(user_msgs),
            "top_pages": sorted(page_counts.items(), key=lambda x: -x[1])[:10],
        }

    def _record(self, event: ConversationEvent) -> None:
        self._events.append(event)
        logger.debug(f"analytics: {event.event_type} session={event.session_id}")
