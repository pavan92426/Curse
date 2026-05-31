from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import get_db_session
from app.repositories.category_repository import CategoryRepository
from app.schemas.category import CategoryCreate, CategoryRead

router = APIRouter(prefix="/categories", tags=["categories"])


@router.get("", response_model=list[CategoryRead])
def list_categories(db: Session = Depends(get_db_session)):
    return CategoryRepository(db).list_all()


@router.post("", response_model=CategoryRead, status_code=201)
def create_category(data: CategoryCreate, db: Session = Depends(get_db_session)):
    repo = CategoryRepository(db)
    if repo.get_by_name(data.name):
        raise HTTPException(400, "Category already exists")
    cat = repo.create(data)
    db.commit()
    db.refresh(cat)
    return cat
