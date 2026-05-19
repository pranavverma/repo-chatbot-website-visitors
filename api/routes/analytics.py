from fastapi import APIRouter

from api.schemas import AnalyticsSummary
from src.analytics.tracker import AnalyticsTracker

router = APIRouter(prefix="/analytics", tags=["analytics"])


def make_router(tracker: AnalyticsTracker) -> APIRouter:
    @router.get("/summary", response_model=AnalyticsSummary)
    def get_summary():
        """Return aggregate chat analytics: sessions, message counts, top pages."""
        return tracker.get_summary()

    return router
