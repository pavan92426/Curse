from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import get_db_session
from app.schemas.dashboard import DashboardBundle
from app.services.dashboard_service import DashboardService

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("/{period}", response_model=DashboardBundle)
def get_dashboard(period: str, db: Session = Depends(get_db_session)):
    if period not in ("week", "month", "year"):
        raise HTTPException(400, "period must be week, month, or year")
    return DashboardService(db).bundle(period)
