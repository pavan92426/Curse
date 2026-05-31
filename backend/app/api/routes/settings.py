from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_db_session
from app.schemas.settings import AppSettingsRead, AppSettingsUpdate, CountryOption
from app.services.settings_service import SettingsService

router = APIRouter(prefix="/settings", tags=["settings"])


@router.get("/countries", response_model=list[CountryOption])
def list_countries():
    return SettingsService.list_countries()


@router.get("", response_model=AppSettingsRead)
def get_settings(db: Session = Depends(get_db_session)):
    return SettingsService(db).get()


@router.patch("", response_model=AppSettingsRead)
def update_settings(data: AppSettingsUpdate, db: Session = Depends(get_db_session)):
    return SettingsService(db).update(data)
