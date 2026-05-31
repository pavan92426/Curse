from decimal import Decimal

from pydantic import BaseModel


class PeriodSpend(BaseModel):
    period: str
    total: Decimal
    transaction_count: int
    avg_per_transaction: Decimal


class CategoryBreakdown(BaseModel):
    category_id: int | None
    category_name: str
    total: Decimal
    percentage: float
    transaction_count: int


class TimeSeriesPoint(BaseModel):
    label: str
    total: Decimal
    transaction_count: int


class ItemBreakdown(BaseModel):
    item_id: int | None
    item_name: str
    total: Decimal
    quantity_sum: Decimal
    unit_price_avg: Decimal
    transaction_count: int


class AnalyticsSummary(BaseModel):
    period: str
    start_date: str
    end_date: str
    total_spend: Decimal
    transaction_count: int
    top_category: str | None
    top_item: str | None
    vs_previous_period_pct: float | None
    by_category: list[CategoryBreakdown]
    by_item: list[ItemBreakdown]
    time_series: list[TimeSeriesPoint]


class CategoryTrend(BaseModel):
    category_id: int | None
    category_name: str
    current_total: Decimal
    previous_total: Decimal
    change_pct: float | None
    current_share_pct: float


class MerchantBreakdown(BaseModel):
    merchant: str
    total: Decimal
    transaction_count: int
    share_pct: float


class OutlierTransaction(BaseModel):
    expense_id: int
    spent_on: str
    amount: Decimal
    merchant: str | None
    item_name: str | None
    category_name: str | None
    vs_period_avg: float


class SpendingPattern(BaseModel):
    weekday_total: Decimal
    weekend_total: Decimal
    weekday_avg_per_day: Decimal
    weekend_avg_per_day: Decimal
    weekend_premium_pct: float | None


class BurnRateAnalysis(BaseModel):
    daily_avg_spend: Decimal
    days_elapsed: int
    days_remaining: int
    projected_period_total: Decimal
    budget_runway_days: int | None
    projected_vs_budget_pct: float | None


class DeepAnalytics(BaseModel):
    category_trends: list[CategoryTrend]
    top_merchants: list[MerchantBreakdown]
    outliers: list[OutlierTransaction]
    spending_pattern: SpendingPattern | None
    burn_rate: BurnRateAnalysis | None
    avg_transaction: Decimal
    median_transaction: Decimal
    largest_transaction: Decimal
    unique_merchants: int
    unique_categories: int
