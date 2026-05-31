from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class DealWatchCreate(BaseModel):
    item_name: str = Field(min_length=1, max_length=200)
    target_price: Decimal | None = None
    category_hint: str | None = None


class DealWatchRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    item_name: str
    target_price: Decimal | None
    category_hint: str | None
    active: bool
    created_at: datetime


class DealRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    retailer: str
    price: Decimal
    original_price: Decimal | None
    url: str | None
    savings_pct: Decimal | None
    fetched_at: datetime


class SavingsInsight(BaseModel):
    item_name: str
    your_avg_price: Decimal
    best_deal_price: Decimal
    potential_savings: Decimal
    savings_pct: float
    recommendation: str
    deals: list[DealRead]
