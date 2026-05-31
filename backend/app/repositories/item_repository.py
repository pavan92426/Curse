from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.item import Item
from app.schemas.item import ItemCreate


class ItemRepository:
    def __init__(self, db: Session):
        self.db = db

    def get(self, item_id: int) -> Item | None:
        return self.db.get(Item, item_id)

    def get_by_name(self, name: str) -> Item | None:
        return self.db.scalar(select(Item).where(Item.name == name))

    def list_all(self) -> list[Item]:
        return list(self.db.scalars(select(Item).order_by(Item.name)).all())

    def get_or_create(self, name: str, category_id: int | None = None) -> Item:
        existing = self.get_by_name(name)
        if existing:
            return existing
        item = Item(name=name, category_id=category_id)
        self.db.add(item)
        self.db.flush()
        return item

    def create(self, data: ItemCreate) -> Item:
        item = Item(name=data.name, category_id=data.category_id, default_unit=data.default_unit)
        self.db.add(item)
        self.db.flush()
        return item
