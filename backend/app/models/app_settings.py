from datetime import datetime

from sqlalchemy import DateTime, Numeric, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class AppSettings(Base):
    """Singleton-style global settings (single row id=1)."""

    __tablename__ = "app_settings"

    id: Mapped[int] = mapped_column(primary_key=True, default=1)
    country_code: Mapped[str] = mapped_column(String(2), default="US")
    locale: Mapped[str] = mapped_column(String(16), default="en-US")
    currency: Mapped[str] = mapped_column(String(3), default="USD")
    monthly_budget: Mapped[float] = mapped_column(Numeric(12, 2), default=3050)
    monthly_income: Mapped[float] = mapped_column(Numeric(12, 2), default=45000)

    llm_provider: Mapped[str] = mapped_column(String(32), default="gemini")  # gemini | openai | anthropic | none
    llm_model: Mapped[str | None] = mapped_column(String(64), nullable=True)
    llm_api_key: Mapped[str | None] = mapped_column(Text, nullable=True)

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
