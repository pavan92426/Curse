from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class ExpenseCreate(BaseModel):
    amount: Decimal = Field(gt=0, decimal_places=2)
    spent_on: date
    currency: str = "USD"
    merchant: str | None = None
    notes: str | None = None
    quantity: Decimal = Field(default=Decimal("1"), gt=0)
    category_id: int | None = None
    item_id: int | None = None
    item_name: str | None = None
    category_name: str | None = None
    source: str = "manual"


class ExpenseUpdate(BaseModel):
    amount: Decimal | None = Field(default=None, gt=0)
    spent_on: date | None = None
    merchant: str | None = None
    notes: str | None = None
    quantity: Decimal | None = Field(default=None, gt=0)
    category_id: int | None = None
    item_id: int | None = None


class ExpenseRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    amount: Decimal
    currency: str
    spent_on: date
    merchant: str | None
    notes: str | None
    quantity: Decimal
    source: str
    category_id: int | None
    item_id: int | None
    created_at: datetime
    updated_at: datetime
    category_name: str | None = None
    item_name: str | None = None
