import os
from decimal import Decimal

from sqlalchemy.orm import Session

from app.localization import COUNTRIES, get_country
from app.models.app_settings import AppSettings
from app.schemas.settings import AppSettingsRead, AppSettingsUpdate, CountryOption
from app.services.llm_gateway import invalidate_llm_clients


DEFAULT_MODELS = {
    "gemini": "gemini-3.5-flash",
    "openai": "gpt-4o-mini",
    "anthropic": "claude-3-5-haiku-latest",
}

# Superseded Gemini IDs still stored in older SQLite rows
_LEGACY_GEMINI_MODELS = frozenset(
    {
        "gemini-2.0-flash",
        "gemini-2.0-flash-exp",
        "gemini-2.0-flash-lite",
        "gemini-3-flash-preview",
    }
)


class SettingsService:
    def __init__(self, db: Session):
        self.db = db

    def _row(self) -> AppSettings:
        row = self.db.get(AppSettings, 1)
        if not row:
            profile = get_country("US")
            row = AppSettings(
                id=1,
                country_code=profile.code,
                locale=profile.locale,
                currency=profile.currency,
            )
            self.db.add(row)
            self.db.commit()
            self.db.refresh(row)
        if not row.llm_api_key:
            env_key = self._env_api_key(row.llm_provider)
            if env_key:
                row.llm_api_key = env_key
                self.db.commit()
        if (
            row.llm_provider.lower() == "gemini"
            and row.llm_model in _LEGACY_GEMINI_MODELS
        ):
            row.llm_model = DEFAULT_MODELS["gemini"]
            self.db.commit()
            invalidate_llm_clients(clear_response_cache=True)
        return row

    @staticmethod
    def _env_api_key(provider: str) -> str | None:
        mapping = {
            "gemini": "GOOGLE_API_KEY",
            "openai": "OPENAI_API_KEY",
            "anthropic": "ANTHROPIC_API_KEY",
        }
        var = mapping.get(provider.lower())
        return os.getenv(var) if var else None

    def get(self) -> AppSettingsRead:
        row = self._row()
        profile = get_country(row.country_code)
        preview = None
        if row.llm_api_key:
            preview = f"…{row.llm_api_key[-4:]}" if len(row.llm_api_key) >= 4 else "****"
        return AppSettingsRead(
            country_code=row.country_code,
            country_name=profile.name,
            locale=row.locale,
            currency=row.currency,
            monthly_budget=Decimal(str(row.monthly_budget)),
            monthly_income=Decimal(str(row.monthly_income)),
            llm_provider=row.llm_provider,
            llm_model=row.llm_model or DEFAULT_MODELS.get(row.llm_provider),
            has_api_key=bool(row.llm_api_key),
            api_key_preview=preview,
        )

    def update(self, data: AppSettingsUpdate) -> AppSettingsRead:
        row = self._row()
        llm_config_changed = False
        if data.country_code:
            profile = get_country(data.country_code)
            row.country_code = profile.code
            row.locale = profile.locale
            row.currency = profile.currency
        if data.monthly_budget is not None:
            row.monthly_budget = data.monthly_budget
        if data.monthly_income is not None:
            row.monthly_income = data.monthly_income
        if data.llm_provider is not None:
            row.llm_provider = data.llm_provider
            llm_config_changed = True
        if data.llm_model is not None:
            row.llm_model = data.llm_model
            llm_config_changed = True
        if data.llm_api_key is not None:
            stripped = data.llm_api_key.strip()
            if stripped:
                row.llm_api_key = stripped
            else:
                row.llm_api_key = self._env_api_key(row.llm_provider)
            llm_config_changed = True
        self.db.commit()
        if llm_config_changed:
            invalidate_llm_clients(clear_response_cache=True)
        return self.get()

    def get_raw(self) -> AppSettings:
        return self._row()

    @staticmethod
    def list_countries() -> list[CountryOption]:
        return [
            CountryOption(code=p.code, name=p.name, currency=p.currency, locale=p.locale)
            for p in COUNTRIES.values()
        ]
