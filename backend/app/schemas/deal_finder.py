from datetime import date
from decimal import Decimal

from pydantic import BaseModel, Field


class DealOfferDetail(BaseModel):
    retailer: str
    store_name: str
    website_url: str
    price: Decimal
    currency: str
    address_or_region: str | None = None
    notes: str | None = None
    meets_target: bool = Field(description="True when price <= what user paid")


class TransactionDealMatch(BaseModel):
    expense_id: int
    item_name: str
    category_name: str | None
    merchant: str | None
    spent_on: date
    your_price: Decimal
    unit_price: Decimal
    currency: str
    matching_deals: list[DealOfferDetail]
    best_deal: DealOfferDetail | None
    savings_vs_paid: Decimal
    agent_note: str | None = None


class DealScanReport(BaseModel):
    country_code: str
    country_name: str
    currency: str
    locale: str
    llm_provider: str
    agent_mode: str  # llm | fallback
    transactions_scanned: int
    total_potential_savings: Decimal
    summary: str
    results: list[TransactionDealMatch]
    llm_cached: bool = False
    llm_calls: int = 0
    llm_duration_ms: int | None = None
