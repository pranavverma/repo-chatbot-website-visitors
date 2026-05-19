import asyncio
import logging
import time
import uuid
from dataclasses import dataclass, field
from typing import Optional

logger = logging.getLogger(__name__)


@dataclass
class Message:
    role: str          # "user" | "assistant"
    content: str
    timestamp: float = field(default_factory=time.time)


@dataclass
class Session:
    id: str
    visitor_id: str    # opaque identifier from the browser (localStorage UUID)
    page_url: str
    messages: list[Message] = field(default_factory=list)
    created_at: float = field(default_factory=time.time)
    last_active: float = field(default_factory=time.time)
    metadata: dict = field(default_factory=dict)  # referrer, user_agent, etc.

    def touch(self) -> None:
        self.last_active = time.time()

    def add_message(self, role: str, content: str) -> Message:
        msg = Message(role=role, content=content)
        self.messages.append(msg)
        self.touch()
        return msg

    def is_expired(self, ttl_seconds: int) -> bool:
        return (time.time() - self.last_active) > ttl_seconds

    def context_window(self, max_messages: int) -> list[dict]:
        """Return the most recent messages in OpenAI format."""
        recent = self.messages[-max_messages:]
        return [{"role": m.role, "content": m.content} for m in recent]


class SessionManager:
    """
    In-memory session store with TTL-based expiry.

    Keeps all active sessions in a dict keyed by session_id.  A background
    task runs every 60 seconds to evict expired sessions so the dict does not
    grow unbounded.
    """

    def __init__(self, ttl_minutes: int = 30):
        self._sessions: dict[str, Session] = {}
        self._ttl = ttl_minutes * 60
        self._lock = asyncio.Lock()

    async def create(self, visitor_id: str, page_url: str, metadata: dict | None = None) -> Session:
        session = Session(
            id=uuid.uuid4().hex,
            visitor_id=visitor_id,
            page_url=page_url,
            metadata=metadata or {},
        )
        async with self._lock:
            self._sessions[session.id] = session
        logger.info(f"Session created: {session.id} visitor={visitor_id}")
        return session

    async def get(self, session_id: str) -> Optional[Session]:
        async with self._lock:
            session = self._sessions.get(session_id)
        if session and session.is_expired(self._ttl):
            await self.close(session_id)
            return None
        return session

    async def get_or_create(
        self,
        session_id: str | None,
        visitor_id: str,
        page_url: str,
        metadata: dict | None = None,
    ) -> Session:
        if session_id:
            session = await self.get(session_id)
            if session:
                return session
        return await self.create(visitor_id, page_url, metadata)

    async def close(self, session_id: str) -> None:
        async with self._lock:
            self._sessions.pop(session_id, None)
        logger.info(f"Session closed: {session_id}")

    async def evict_expired(self) -> int:
        """Remove expired sessions and return the count evicted."""
        async with self._lock:
            expired = [
                sid for sid, s in self._sessions.items()
                if s.is_expired(self._ttl)
            ]
            for sid in expired:
                del self._sessions[sid]
        if expired:
            logger.info(f"Evicted {len(expired)} expired session(s)")
        return len(expired)

    @property
    def active_count(self) -> int:
        return len(self._sessions)

    def all_sessions(self) -> list[Session]:
        return list(self._sessions.values())
