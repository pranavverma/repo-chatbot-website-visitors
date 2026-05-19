import logging

from fastapi import APIRouter, HTTPException, WebSocket, WebSocketDisconnect

from api.schemas import MessageResponse, SendMessageRequest, StartSessionRequest, StartSessionResponse
from src.analytics.tracker import AnalyticsTracker
from src.chat.engine import ChatEngine
from src.sessions.manager import SessionManager

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/chat", tags=["chat"])


def make_router(session_mgr: SessionManager, engine: ChatEngine, tracker: AnalyticsTracker) -> APIRouter:
    @router.post("/session", response_model=StartSessionResponse)
    async def start_session(req: StartSessionRequest):
        """
        Create or resume a visitor session.
        Returns a session_id that the frontend uses for all subsequent requests.
        """
        session = await session_mgr.get_or_create(
            session_id=req.session_id,
            visitor_id=req.visitor_id,
            page_url=req.page_url,
            metadata=req.metadata,
        )
        if not req.session_id or req.session_id != session.id:
            tracker.track_session_start(session.id, req.visitor_id, req.page_url, req.metadata)
        return StartSessionResponse(session_id=session.id)

    @router.post("/message/{session_id}", response_model=MessageResponse)
    async def send_message(session_id: str, req: SendMessageRequest):
        """
        Send a message and receive a complete reply (non-streaming).
        Useful for environments where WebSocket is unavailable.
        """
        session = await session_mgr.get(session_id)
        if not session:
            raise HTTPException(status_code=404, detail="Session not found or expired.")

        reply = await engine.reply(session, req.message)

        tracker.track_message(session_id, session.visitor_id, session.page_url, "user", len(req.message))
        tracker.track_message(session_id, session.visitor_id, session.page_url, "assistant", len(reply))

        return MessageResponse(reply=reply, session_id=session_id)

    @router.websocket("/ws/{session_id}")
    async def websocket_chat(websocket: WebSocket, session_id: str):
        """
        WebSocket endpoint for real-time streaming chat.

        Protocol:
          Client sends: plain text message
          Server sends: token chunks as they arrive, then "<<END>>" when done
        """
        await websocket.accept()
        session = await session_mgr.get(session_id)
        if not session:
            await websocket.send_text("ERROR: Session not found or expired.")
            await websocket.close()
            return

        logger.info(f"WebSocket connected: {session_id}")
        try:
            while True:
                user_message = await websocket.receive_text()
                if not user_message.strip():
                    continue

                tracker.track_message(session_id, session.visitor_id, session.page_url, "user", len(user_message))

                full_reply = []
                async for token in engine.stream_reply(session, user_message):
                    await websocket.send_text(token)
                    full_reply.append(token)

                # Signal to the client that the stream is complete
                await websocket.send_text("<<END>>")
                tracker.track_message(session_id, session.visitor_id, session.page_url, "assistant", len("".join(full_reply)))

        except WebSocketDisconnect:
            logger.info(f"WebSocket disconnected: {session_id}")
            tracker.track_session_end(session_id, session.visitor_id, session.page_url, len(session.messages))

    return router
