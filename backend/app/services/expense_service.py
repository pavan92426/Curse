from datetime import date

from sqlalchemy.orm import Session

from app.repositories.category_repository import CategoryRepository
from app.repositories.expense_repository import ExpenseRepository
from app.repositories.item_repository import ItemRepository
from app.schemas.expense import ExpenseCreate, ExpenseRead, ExpenseUpdate


class ExpenseService:
    def __init__(self, db: Session):
        self.db = db
        self.expenses = ExpenseRepository(db)
        self.categories = CategoryRepository(db)
        self.items = ItemRepository(db)

    def _resolve_ids(self, data: ExpenseCreate) -> tuple[int | None, int | None]:
        category_id = data.category_id
        item_id = data.item_id
        if data.category_name and not category_id:
            category_id = self.categories.get_or_create(data.category_name.strip()).id
        if data.item_name and not item_id:
            item_id = self.items.get_or_create(
                data.item_name.strip(), category_id=category_id
            ).id
        return category_id, item_id

    def _to_read(self, expense) -> ExpenseRead:
        return ExpenseRead(
            id=expense.id,
            amount=expense.amount,
            currency=expense.currency,
            spent_on=expense.spent_on,
            merchant=expense.merchant,
            notes=expense.notes,
            quantity=expense.quantity,
            source=expense.source,
            category_id=expense.category_id,
            item_id=expense.item_id,
            created_at=expense.created_at,
            updated_at=expense.updated_at,
            category_name=expense.category.name if expense.category else None,
            item_name=expense.item.name if expense.item else None,
        )

    def create(self, data: ExpenseCreate) -> ExpenseRead:
        category_id, item_id = self._resolve_ids(data)
        expense = self.expenses.create(data, category_id, item_id)
        self.db.commit()
        self.db.refresh(expense)
        return self._to_read(expense)

    def list(
        self,
        start: date | None = None,
        end: date | None = None,
        category_id: int | None = None,
        item_id: int | None = None,
    ) -> list[ExpenseRead]:
        rows = self.expenses.list(start=start, end=end, category_id=category_id, item_id=item_id)
        return [self._to_read(e) for e in rows]

    def get(self, expense_id: int) -> ExpenseRead | None:
        expense = self.expenses.get(expense_id)
        if not expense:
            return None
        return self._to_read(expense)

    def update(self, expense_id: int, data: ExpenseUpdate) -> ExpenseRead | None:
        expense = self.expenses.get(expense_id)
        if not expense:
            return None
        self.expenses.update(expense, data)
        self.db.commit()
        self.db.refresh(expense)
        return self._to_read(expense)

    def delete(self, expense_id: int) -> bool:
        expense = self.expenses.get(expense_id)
        if not expense:
            return False
        self.expenses.delete(expense)
        self.db.commit()
        return True
