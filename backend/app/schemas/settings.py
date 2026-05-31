from decimal import Decimal

from pydantic import BaseModel, Field


class CountryOption(BaseModel):
    code: str
    name: str
    currency: str
    locale: str


class AppSettingsRead(BaseModel):
    country_code: str
    country_name: str
    locale: str
    currency: str
    monthly_budget: Decimal
    monthly_income: Decimal
    llm_provider: str
    llm_model: str | None
    has_api_key: bool
    api_key_preview: str | None


class AppSettingsUpdate(BaseModel):
    country_code: str | None = Field(None, min_length=2, max_length=2)
    monthly_budget: Decimal | None = None
    monthly_income: Decimal | None = None
    llm_provider: str | None = None
    llm_model: str | None = None
    llm_api_key: str | None = Field(
        None,
        description="Set or replace API key; omit to keep existing; empty string clears and reloads from .env",
    )
