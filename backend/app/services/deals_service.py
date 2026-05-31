"""Real-time deal discovery and savings vs your spending history."""

from __future__ import annotations

import random
from datetime import datetime, timedelta
from decimal import Decimal

import httpx
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models.deal import Deal, DealWatch
from app.schemas.deal_finder import DealScanReport
from app.services.deal_agent import DealAgent
from app.services.settings_service import SettingsService
from app.models.expense import Expense
from app.models.item import Item
from app.schemas.deal import DealRead, DealWatchCreate, DealWatchRead, SavingsInsight


RETAILERS = ["Amazon", "Walmart", "Target", "Costco", "Kroger", "Whole Foods", "Best Buy"]


class DealsService:
    def __init__(self, db: Session):
        self.db = db
        self.settings = get_settings()

    def list_watches(self) -> list[DealWatchRead]:
        watches = self.db.scalars(select(DealWatch).where(DealWatch.active).order_by(DealWatch.id.desc())).all()
        return [DealWatchRead.model_validate(w) for w in watches]

    def create_watch(self, data: DealWatchCreate) -> DealWatchRead:
        watch = DealWatch(
            item_name=data.item_name.strip(),
            target_price=data.target_price,
            category_hint=data.category_hint,
        )
        self.db.add(watch)
        self.db.commit()
        self.db.refresh(watch)
        return DealWatchRead.model_validate(watch)

    def delete_watch(self, watch_id: int) -> bool:
        watch = self.db.get(DealWatch, watch_id)
        if not watch:
            return False
        watch.active = False
        self.db.commit()
        return True

    async def fetch_deals_for_item(self, item_name: str, limit: int = 5) -> list[DealRead]:
        """Fetch deals from configured API or intelligent mock based on your spend."""
        deals = await self._external_deals(item_name, limit)
        if not deals:
            deals = self._mock_deals(item_name, limit)
        self._cache_deals(deals, item_name)
        return deals

    async def _external_deals(self, item_name: str, limit: int) -> list[DealRead]:
        if not self.settings.deals_api_url:
            return []
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.get(
                    self.settings.deals_api_url,
                    params={"q": item_name, "limit": limit},
                    headers={"Authorization": f"Bearer {self.settings.deals_api_key}"}
                    if self.settings.deals_api_key
                    else {},
                )
                resp.raise_for_status()
                data = resp.json()
            results = data if isinstance(data, list) else data.get("deals", [])
            out: list[DealRead] = []
            for d in results[:limit]:
                price = Decimal(str(d.get("price", 0)))
                orig = Decimal(str(d["original_price"])) if d.get("original_price") else None
                savings = None
                if orig and orig > 0:
                    savings = ((orig - price) / orig * 100).quantize(Decimal("0.1"))
                out.append(
                    DealRead(
                        id=0,
                        title=d.get("title", item_name),
                        retailer=d.get("retailer", "Unknown"),
                        price=price,
                        original_price=orig,
                        url=d.get("url"),
                        savings_pct=savings,
                        fetched_at=datetime.utcnow(),
                    )
                )
            return out
        except Exception:
            return []

    def _mock_deals(self, item_name: str, limit: int) -> list[DealRead]:
        """Simulated live deals — replace with real affiliate/price APIs in production."""
        base = self._your_avg_price(item_name) or Decimal("29.99")
        rng = random.Random(hash(item_name) % 2**32)
        deals: list[DealRead] = []
        for i in range(limit):
            discount = Decimal(str(rng.uniform(0.05, 0.35)))
            price = (base * (1 - discount)).quantize(Decimal("0.01"))
            orig = base.quantize(Decimal("0.01"))
            deals.append(
                DealRead(
                    id=0,
                    title=f"{item_name} — {RETAILERS[i % len(RETAILERS)]} offer",
                    retailer=RETAILERS[i % len(RETAILERS)],
                    price=price,
                    original_price=orig,
                    url=f"https://example.com/deal/{item_name.replace(' ', '-').lower()}",
                    savings_pct=(discount * 100).quantize(Decimal("0.1")),
                    fetched_at=datetime.utcnow(),
                )
            )
        deals.sort(key=lambda d: d.price)
        return deals

    def _your_avg_price(self, item_name: str) -> Decimal | None:
        row = self.db.execute(
            select(func.avg(Expense.amount / Expense.quantity))
            .join(Item, Expense.item_id == Item.id)
            .where(Item.name.ilike(f"%{item_name}%"))
        ).scalar()
        if row is None:
            return None
        return Decimal(str(row)).quantize(Decimal("0.01"))

    def _cache_deals(self, deals: list[DealRead], item_name: str) -> None:
        watch = self.db.scalar(select(DealWatch).where(DealWatch.item_name == item_name).limit(1))
        cutoff = datetime.utcnow() - timedelta(hours=1)
        if watch:
            old = self.db.scalars(
                select(Deal).where(Deal.watch_id == watch.id, Deal.fetched_at >= cutoff)
            ).all()
            if old:
                return
        for d in deals:
            deal = Deal(
                watch_id=watch.id if watch else None,
                title=d.title,
                retailer=d.retailer,
                price=d.price,
                original_price=d.original_price,
                url=d.url,
                savings_pct=d.savings_pct,
            )
            self.db.add(deal)
        self.db.commit()

    async def savings_insight(self, item_name: str) -> SavingsInsight:
        avg = self._your_avg_price(item_name) or Decimal("0")
        deals = await self.fetch_deals_for_item(item_name, limit=5)
        best = deals[0] if deals else None
        best_price = best.price if best else avg
        potential = max(Decimal("0"), avg - best_price).quantize(Decimal("0.01"))
        pct = float(potential / avg * 100) if avg > 0 else 0.0

        if avg <= 0:
            rec = "Add expenses for this item to compare against live deals."
        elif potential > 0:
            rec = f"Switch to {best.retailer} at ${best_price} — save ${potential} per unit vs your average."
        else:
            rec = "You're already at or below current market deals. Nice work."

        return SavingsInsight(
            item_name=item_name,
            your_avg_price=avg,
            best_deal_price=best_price,
            potential_savings=potential,
            savings_pct=round(pct, 1),
            recommendation=rec,
            deals=deals,
        )

    async def refresh_all_watches(self) -> list[SavingsInsight]:
        insights: list[SavingsInsight] = []
        for watch in self.list_watches():
            insights.append(await self.savings_insight(watch.item_name))
        return insights

    def scan_recent_deals(self, limit: int = 10, force_refresh: bool = False) -> DealScanReport:
        settings_row = SettingsService(self.db).get_raw()
        return DealAgent(self.db, settings_row).scan_recent(limit=limit, force_refresh=force_refresh)
