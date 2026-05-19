from pydantic import BaseModel, Field


class StartSessionRequest(BaseModel):
    visitor_id: str = Field(..., description="Opaque visitor identifier (e.g. localStorage UUID).")
    page_url: str = Field(..., description="Current page URL where the widget is open.")
    session_id: str | None = Field(default=None, description="Existing session ID to resume.")
    metadata: dict = Field(default_factory=dict, description="Optional: referrer, user_agent, etc.")


class StartSessionResponse(BaseModel):
    session_id: str
    message: str = "Session started. Send messages via WebSocket at /ws/{session_id}"


class SendMessageRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=2000)


class MessageResponse(BaseModel):
    reply: str
    session_id: str


class AnalyticsSummary(BaseModel):
    total_sessions: int
    total_messages: int
    user_messages: int
    top_pages: list[tuple[str, int]]


class HealthResponse(BaseModel):
    status: str
    active_sessions: int
    model: str
