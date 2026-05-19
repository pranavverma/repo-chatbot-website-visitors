import asyncio
import logging
from contextlib import asynccontextmanager

import yaml
from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from api.routes.analytics import make_router as make_analytics_router
from api.routes.chat import make_router as make_chat_router
from api.schemas import HealthResponse
from src.analytics.tracker import AnalyticsTracker
from src.chat.engine import ChatEngine
from src.sessions.manager import SessionManager

load_dotenv()
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)


def _load_config(path: str = "config/config.yaml") -> dict:
    with open(path) as f:
        return yaml.safe_load(f)


cfg = _load_config()
session_mgr = SessionManager(ttl_minutes=cfg["session"]["ttl_minutes"])
engine = ChatEngine(cfg)
tracker = AnalyticsTracker(log_messages=cfg["analytics"].get("log_messages", False))


async def _eviction_loop() -> None:
    """Background task: purge expired sessions every 60 seconds."""
    while True:
        await asyncio.sleep(60)
        await session_mgr.evict_expired()


@asynccontextmanager
async def lifespan(app: FastAPI):
    task = asyncio.create_task(_eviction_loop())
    yield
    task.cancel()


app = FastAPI(
    title="Website Visitor Chatbot API",
    description=(
        "Real-time AI chat assistant for website visitors. "
        "Connects via WebSocket for streaming responses or HTTP for single-turn messages. "
        "Includes session management and lightweight analytics."
    ),
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=cfg["server"]["cors_origins"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register route modules
app.include_router(make_chat_router(session_mgr, engine, tracker))
app.include_router(make_analytics_router(tracker))

# Serve the embeddable widget and demo page as static files
app.mount("/widget", StaticFiles(directory="frontend"), name="frontend")


@app.get("/health", response_model=HealthResponse)
def health():
    return HealthResponse(
        status="ok",
        active_sessions=session_mgr.active_count,
        model=cfg["openai"]["model"],
    )
