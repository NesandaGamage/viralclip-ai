"""Real YouTube Shorts analytics overview and live metric sync endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.entities import User
from app.schemas.analytics import AnalyticsOverviewResponse
from app.services.youtube_analytics import build_analytics_overview, sync_uploaded_shorts_analytics

router = APIRouter(prefix="/api/analytics", tags=["analytics"])


@router.get("/overview", response_model=AnalyticsOverviewResponse)
def analytics_overview(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AnalyticsOverviewResponse:
    return AnalyticsOverviewResponse(**build_analytics_overview(db, user.id))


@router.post("/sync")
def trigger_analytics_sync(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    try:
        return sync_uploaded_shorts_analytics(db, user.id)
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
