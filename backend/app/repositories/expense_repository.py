from datetime import date
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.models.category import Category
from app.models.expense import Expense
from app.models.item import Item
from app.schemas.expense import ExpenseCreate, ExpenseUpdate


class ExpenseRepository:
    def __init__(self, db: Session):
        self.db = db

    def get(self, expense_id: int) -> Expense | None:
        return self.db.get(Expense, expense_id)

    def list(
        self,
        *,
        start: date | None = None,
        end: date | None = None,
        category_id: int | None = None,
        item_id: int | None = None,
        limit: int = 500,
        offset: int = 0,
    ) -> list[Expense]:
        q = (
            select(Expense)
            .options(joinedload(Expense.category), joinedload(Expense.item))
            .order_by(Expense.spent_on.desc(), Expense.id.desc())
        )
        if start:
            q = q.where(Expense.spent_on >= start)
        if end:
            q = q.where(Expense.spent_on <= end)
        if category_id:
            q = q.where(Expense.category_id == category_id)
        if item_id:
            q = q.where(Expense.item_id == item_id)
        return list(self.db.scalars(q.limit(limit).offset(offset)).unique().all())

    def create(self, data: ExpenseCreate, category_id: int | None, item_id: int | None) -> Expense:
        expense = Expense(
            amount=data.amount,
            spent_on=data.spent_on,
            currency=data.currency,
            merchant=data.merchant,
            notes=data.notes,
            quantity=data.quantity,
            source=data.source,
            category_id=category_id,
            item_id=item_id,
        )
        self.db.add(expense)
        self.db.flush()
        return expense

    def update(self, expense: Expense, data: ExpenseUpdate) -> Expense:
        for field, value in data.model_dump(exclude_unset=True).items():
            setattr(expense, field, value)
        self.db.flush()
        return expense

    def delete(self, expense: Expense) -> None:
        self.db.delete(expense)

    def sum_between(self, start: date, end: date) -> Decimal:
        total = self.db.scalar(
            select(func.coalesce(func.sum(Expense.amount), 0)).where(
                Expense.spent_on >= start, Expense.spent_on <= end
            )
        )
        return Decimal(str(total or 0))

    def count_between(self, start: date, end: date) -> int:
        return int(
            self.db.scalar(
                select(func.count(Expense.id)).where(
                    Expense.spent_on >= start, Expense.spent_on <= end
                )
            )
            or 0
        )
