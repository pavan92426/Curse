from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, HttpUrl

ImportMode = Literal["auto", "classic", "vision"]


class ExtractedExpenseRow(BaseModel):
    amount: Decimal = Field(gt=0)
    spent_on: date
    item_name: str | None = None
    category_name: str | None = None
    merchant: str | None = None
    notes: str | None = None
    quantity: Decimal = Field(default=Decimal("1"), gt=0)
    confidence: float | None = Field(None, ge=0, le=1)
    source_file: str | None = None


class ImportPreviewResponse(BaseModel):
    filename: str
    file_kind: str
    extraction_method: str
    mode_requested: str
    rows: list[ExtractedExpenseRow]
    warnings: list[str] = Field(default_factory=list)
    row_count: int
    llm_cached: bool = False
    llm_calls: int = 0
    llm_duration_ms: int | None = None


class ImportCommitRequest(BaseModel):
    filename: str
    source: str
    extraction_method: str
    rows: list[ExtractedExpenseRow]


class ImportResult(BaseModel):
    job_id: int
    rows_imported: int
    status: str
    message: str
    extraction_method: str | None = None


class ImportJobRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    filename: str
    file_type: str
    status: str
    rows_imported: int
    error_message: str | None
    created_at: datetime


class ApiImportRequest(BaseModel):
    url: HttpUrl
    headers: dict[str, str] = Field(default_factory=dict)
    amount_field: str = "amount"
    date_field: str = "date"
    merchant_field: str | None = "merchant"
    category_field: str | None = "category"
    item_field: str | None = "item"
