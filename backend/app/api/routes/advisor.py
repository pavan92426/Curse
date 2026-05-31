from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import get_db_session
from app.schemas.advisor import AdvisorReport
from app.services.advisor_service import AdvisorService

router = APIRouter(prefix="/advisor", tags=["advisor"])


@router.get("/{period}", response_model=AdvisorReport)
def get_advisor_report(period: str, db: Session = Depends(get_db_session)):
    if period not in ("week", "month", "year"):
        raise HTTPException(400, "period must be week, month, or year")
    return AdvisorService(db).report(period)
