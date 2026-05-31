from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.deps import get_db_session
from app.schemas.analytics import AnalyticsSummary, PeriodSpend
from app.services.analytics_service import AnalyticsService

router = APIRouter(prefix="/analytics", tags=["analytics"])


@router.get("/period/{period}", response_model=PeriodSpend)
def period_spend(
    period: str,
    ref: date | None = Query(None, description="Reference date (default: today)"),
    db: Session = Depends(get_db_session),
):
    if period not in ("week", "month", "year"):
        raise HTTPException(400, "period must be week, month, or year")
    return AnalyticsService(db).period_spend(period, ref)


@router.get("/summary/{period}", response_model=AnalyticsSummary)
def analytics_summary(
    period: str,
    ref: date | None = None,
    db: Session = Depends(get_db_session),
):
    if period not in ("week", "month", "year"):
        raise HTTPException(400, "period must be week, month, or year")
    return AnalyticsService(db).summary(period, ref)
