from decimal import Decimal

from pydantic import BaseModel, Field

from app.schemas.analytics import (
    CategoryBreakdown,
    DeepAnalytics,
    ItemBreakdown,
    TimeSeriesPoint,
)

class AdvisorInsight(BaseModel):
    """Single actionable insight for the user."""

    id: str
    title: str
    detail: str
    kind: str = Field(description="warning | tip | success | save | review")
    priority: int = Field(ge=1, le=5, description="1 = highest")
    impact_amount: Decimal | None = None
    metric_label: str | None = None
    metric_value: str | None = None
    cta_label: str | None = None
    cta_page: str | None = None


class AdvisorReport(BaseModel):
    period: str
    health_score: int = Field(ge=0, le=100)
    health_label: str
    headline: str
    summary: str
    total_spent: Decimal
    monthly_income: Decimal
    monthly_budget: Decimal
    net_savings: Decimal
    savings_rate_pct: float
    budget_used_pct: float
    potential_monthly_savings: Decimal
    vs_previous_period_pct: float | None
    insights: list[AdvisorInsight]
    quick_wins: list[str]
    # Deep analysis payload for charts & tables
    analysis_mode: str = Field(description="computed | llm_enhanced")
    data_points_analyzed: int = 0
    start_date: str = ""
    end_date: str = ""
    by_category: list[CategoryBreakdown] = []
    by_item: list[ItemBreakdown] = []
    time_series: list[TimeSeriesPoint] = []
    deep_analytics: DeepAnalytics | None = None