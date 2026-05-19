import logging
from typing import AsyncIterator

from openai import AsyncOpenAI

from src.sessions.manager import Session

logger = logging.getLogger(__name__)


class ChatEngine:
    """
    Wraps the OpenAI Chat Completions API.

    Each call to reply() or stream_reply() builds the full message list from
    the session history, prepends the system prompt, and calls the API.
    The response is appended to the session before returning so the next
    call will include it as context.
    """

    def __init__(self, cfg: dict):
        self._client = AsyncOpenAI()  # reads OPENAI_API_KEY from env
        self._model = cfg["openai"]["model"]
        self._temperature = cfg["openai"]["temperature"]
        self._max_tokens = cfg["openai"]["max_tokens"]
        self._system_prompt = cfg["openai"]["system_prompt"].strip()
        self._max_history = cfg["session"]["max_history_messages"]

    async def reply(self, session: Session, user_message: str) -> str:
        """
        Send a user message, get a complete response, update session history,
        and return the assistant's reply text.
        """
        session.add_message("user", user_message)
        messages = self._build_messages(session)

        response = await self._client.chat.completions.create(
            model=self._model,
            messages=messages,
            temperature=self._temperature,
            max_tokens=self._max_tokens,
        )

        reply_text = response.choices[0].message.content.strip()
        session.add_message("assistant", reply_text)
        logger.debug(f"[{session.id}] user={user_message[:60]!r} → assistant={reply_text[:60]!r}")
        return reply_text

    async def stream_reply(self, session: Session, user_message: str) -> AsyncIterator[str]:
        """
        Stream the assistant reply token by token.  Accumulates the full text
        and saves it to the session after the stream completes.
        """
        session.add_message("user", user_message)
        messages = self._build_messages(session)

        full_reply = []
        async with await self._client.chat.completions.create(
            model=self._model,
            messages=messages,
            temperature=self._temperature,
            max_tokens=self._max_tokens,
            stream=True,
        ) as stream:
            async for chunk in stream:
                delta = chunk.choices[0].delta.content
                if delta:
                    full_reply.append(delta)
                    yield delta

        session.add_message("assistant", "".join(full_reply))

    def _build_messages(self, session: Session) -> list[dict]:
        """Prepend the system prompt to the session's context window."""
        return [
            {"role": "system", "content": self._system_prompt},
            *session.context_window(self._max_history),
        ]
