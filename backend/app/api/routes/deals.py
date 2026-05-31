from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import get_db_session
from app.schemas.deal import DealRead, DealWatchCreate, DealWatchRead, SavingsInsight
from app.schemas.deal_finder import DealScanReport
from app.services.deals_service import DealsService

router = APIRouter(prefix="/deals", tags=["deals"])


@router.get("/watches", response_model=list[DealWatchRead])
def list_watches(db: Session = Depends(get_db_session)):
    return DealsService(db).list_watches()


@router.post("/watches", response_model=DealWatchRead, status_code=201)
def create_watch(data: DealWatchCreate, db: Session = Depends(get_db_session)):
    return DealsService(db).create_watch(data)


@router.delete("/watches/{watch_id}", status_code=204)
def delete_watch(watch_id: int, db: Session = Depends(get_db_session)):
    if not DealsService(db).delete_watch(watch_id):
        raise HTTPException(404, "Watch not found")


@router.get("/search/{item_name}", response_model=list[DealRead])
async def search_deals(item_name: str, db: Session = Depends(get_db_session)):
    return await DealsService(db).fetch_deals_for_item(item_name)


@router.get("/insight/{item_name}", response_model=SavingsInsight)
async def savings_insight(item_name: str, db: Session = Depends(get_db_session)):
    return await DealsService(db).savings_insight(item_name)


@router.post("/refresh", response_model=list[SavingsInsight])
async def refresh_watches(db: Session = Depends(get_db_session)):
    return await DealsService(db).refresh_all_watches()


@router.post("/scan-recent", response_model=DealScanReport)
def scan_recent_transactions(
    limit: int = 10,
    force_refresh: bool = False,
    db: Session = Depends(get_db_session),
):
    """Scan last N transactions — one batched LLM call, cached 1h unless force_refresh."""
    if limit < 1 or limit > 20:
        limit = 10
    return DealsService(db).scan_recent_deals(limit=limit, force_refresh=force_refresh)
