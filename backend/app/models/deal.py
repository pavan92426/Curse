from datetime import datetime
from decimal import Decimal

from sqlalchemy import Boolean, DateTime, ForeignKey, Numeric, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class DealWatch(Base):
    """User watches an item for price drops."""

    __tablename__ = "deal_watches"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    item_name: Mapped[str] = mapped_column(String(200), index=True)
    target_price: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    category_hint: Mapped[str | None] = mapped_column(String(100))
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    deals: Mapped[list["Deal"]] = relationship(back_populates="watch")


class Deal(Base):
    """Cached deal snapshot from external APIs."""

    __tablename__ = "deals"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    watch_id: Mapped[int | None] = mapped_column(ForeignKey("deal_watches.id"))
    title: Mapped[str] = mapped_column(String(300))
    retailer: Mapped[str] = mapped_column(String(120))
    price: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    original_price: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    url: Mapped[str | None] = mapped_column(Text)
    savings_pct: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    watch: Mapped["DealWatch | None"] = relationship(back_populates="deals")
