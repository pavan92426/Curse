from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_db_session
from app.services.seed_service import SeedService

router = APIRouter(prefix="/seed", tags=["seed"])


@router.post("")
def seed_database(db: Session = Depends(get_db_session)):
    svc = SeedService(db)
    cats = svc.seed_categories()
    expenses = svc.seed_demo_expenses()
    return {"categories_added": cats, "demo_expenses_added": expenses}
