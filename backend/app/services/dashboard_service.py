from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.category import Category
from app.models.expense import Expense
from app.repositories.expense_repository import ExpenseRepository
from app.schemas.dashboard import DashboardBundle
from app.schemas.expense import ExpenseRead
from app.services.analytics_service import AnalyticsService
from app.services.settings_service import SettingsService


class DashboardService:
    def __init__(self, db: Session):
        self.db = db

    def bundle(self, period: str) -> DashboardBundle:
        summary = AnalyticsService(self.db).summary(period)
        expenses = ExpenseRepository(self.db).list(limit=8)
        expense_reads = [
            ExpenseRead(
                id=e.id,
                amount=e.amount,
                currency=e.currency,
                spent_on=e.spent_on,
                merchant=e.merchant,
                notes=e.notes,
                quantity=e.quantity,
                source=e.source,
                category_id=e.category_id,
                item_id=e.item_id,
                created_at=e.created_at,
                updated_at=e.updated_at,
                category_name=e.category.name if e.category else None,
                item_name=e.item.name if e.item else None,
            )
            for e in expenses
        ]
        sub_count = int(
            self.db.scalar(
                select(func.count(Expense.id))
                .join(Category, Expense.category_id == Category.id)
                .where(Category.name.ilike("%subscription%"))
            )
            or 0
        )
        cfg = SettingsService(self.db).get()
        return DashboardBundle(
            summary=summary,
            recent_expenses=expense_reads,
            subscription_count=sub_count,
            monthly_budget=cfg.monthly_budget,
            monthly_income=cfg.monthly_income,
        )
