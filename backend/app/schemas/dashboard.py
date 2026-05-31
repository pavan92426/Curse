from decimal import Decimal

from pydantic import BaseModel

from app.schemas.analytics import AnalyticsSummary
from app.schemas.expense import ExpenseRead


class DashboardBundle(BaseModel):
    summary: AnalyticsSummary
    recent_expenses: list[ExpenseRead]
    subscription_count: int
    monthly_budget: Decimal
    monthly_income: Decimal
