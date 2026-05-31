from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.category import Category
from app.schemas.category import CategoryCreate


class CategoryRepository:
    def __init__(self, db: Session):
        self.db = db

    def get(self, category_id: int) -> Category | None:
        return self.db.get(Category, category_id)

    def get_by_name(self, name: str) -> Category | None:
        exact = self.db.scalar(select(Category).where(Category.name == name))
        if exact:
            return exact
        target = name.strip().lower()
        for cat in self.list_all():
            if cat.name.strip().lower() == target:
                return cat
        return None

    def list_all(self) -> list[Category]:
        return list(self.db.scalars(select(Category).order_by(Category.name)).all())

    def get_or_create(self, name: str, icon: str = "📦", color: str = "#14b8a6") -> Category:
        existing = self.get_by_name(name)
        if existing:
            return existing
        cat = Category(name=name, icon=icon, color=color)
        self.db.add(cat)
        self.db.flush()
        return cat

    def create(self, data: CategoryCreate) -> Category:
        cat = Category(name=data.name, icon=data.icon, color=data.color)
        self.db.add(cat)
        self.db.flush()
        return cat
