"""LangChain deal-hunting agent — compares recent purchases to localized offers."""

from __future__ import annotations

import json
import logging
import random
from datetime import date
from decimal import Decimal
from typing import TYPE_CHECKING

from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.localization import CountryProfile, get_country
from app.models.app_settings import AppSettings
from app.repositories.expense_repository import ExpenseRepository
from app.schemas.deal_finder import DealOfferDetail, DealScanReport, TransactionDealMatch
from app.services.llm_gateway import LLMRateLimitError, configure_logging, invoke_structured, make_cache_key

logger = logging.getLogger("smartspend.llm")


class _DealOfferLLM(BaseModel):
    retailer: str
    store_name: str
    website_url: str
    price: float
    currency: str
    address_or_region: str | None = None
    notes: str | None = None


class _TransactionResultLLM(BaseModel):
    expense_id: int
    item_name: str
    your_price: float
    matching_deals: list[_DealOfferLLM] = Field(
        description="Only offers with price <= your_price in the target country"
    )
    agent_note: str | None = None


class _BatchScanLLM(BaseModel):
    summary: str
    results: list[_TransactionResultLLM]


class DealAgent:
    def __init__(self, db: Session, settings_row: AppSettings):
        self.db = db
        self.settings = settings_row
        self.country = get_country(settings_row.country_code)

    def scan_recent(self, limit: int = 10, force_refresh: bool = False) -> DealScanReport:
        expenses = ExpenseRepository(self.db).list(limit=limit)
        if not expenses:
            return DealScanReport(
                country_code=self.country.code,
                country_name=self.country.name,
                currency=self.country.currency,
                locale=self.country.locale,
                llm_provider=self.settings.llm_provider,
                agent_mode="none",
                transactions_scanned=0,
                total_potential_savings=Decimal("0"),
                summary="No transactions yet. Add or import expenses to scan for deals.",
                results=[],
            )

        use_llm = (
            self.settings.llm_provider not in ("none", "")
            and bool(self.settings.llm_api_key)
        )
        agent_summary = ""
        llm_meta = {"llm_calls": 0, "llm_cached": False, "llm_duration_ms": None}
        if use_llm:
            try:
                llm_results, agent_summary, llm_meta = self._scan_with_langchain(
                    expenses, force_refresh=force_refresh
                )
                mode = "llm"
            except LLMRateLimitError as e:
                logger.warning("llm: deal_scan quota exceeded, using fallback: %s", e)
                llm_results = self._scan_fallback(expenses)
                agent_summary = (
                    "Rate limit reached — showing offline estimates. "
                    "Wait 1–2 minutes before scanning again."
                )
                mode = "fallback"
            except Exception as e:
                logger.warning("llm: deal_scan failed, using fallback: %s", e)
                llm_results = self._scan_fallback(expenses)
                agent_summary = ""
                mode = "fallback"
        else:
            llm_results = self._scan_fallback(expenses)
            mode = "fallback"

        matches: list[TransactionDealMatch] = []
        total_save = Decimal("0")
        for exp, offers, note in llm_results:
            unit = (exp.amount / exp.quantity) if exp.quantity else exp.amount
            your_price = exp.amount
            deal_details = [self._to_detail(o, unit) for o in offers if o.price <= float(unit)]
            deal_details.sort(key=lambda d: d.price)
            best = deal_details[0] if deal_details else None
            save = max(Decimal("0"), unit - best.price).quantize(Decimal("0.01")) if best else Decimal("0")
            total_save += save
            cat_name = exp.category.name if exp.category else None
            item_name = exp.item.name if exp.item else exp.merchant or "Purchase"
            matches.append(
                TransactionDealMatch(
                    expense_id=exp.id,
                    item_name=item_name,
                    category_name=cat_name,
                    merchant=exp.merchant,
                    spent_on=exp.spent_on,
                    your_price=your_price,
                    unit_price=unit.quantize(Decimal("0.01")),
                    currency=self.country.currency,
                    matching_deals=deal_details,
                    best_deal=best,
                    savings_vs_paid=save,
                    agent_note=note,
                )
            )

        summary = agent_summary
        if not summary:
            with_deals = sum(1 for m in matches if m.best_deal)
            summary = (
                f"Scanned {len(matches)} recent purchases in {self.country.name}. "
                f"Found better or equal prices for {with_deals} item(s). "
                f"Potential savings: {self._fmt(total_save)}."
            )

        return DealScanReport(
            country_code=self.country.code,
            country_name=self.country.name,
            currency=self.country.currency,
            locale=self.country.locale,
            llm_provider=self.settings.llm_provider,
            agent_mode=mode,
            transactions_scanned=len(matches),
            total_potential_savings=total_save.quantize(Decimal("0.01")),
            summary=summary,
            results=matches,
            llm_cached=bool(llm_meta.get("cached")),
            llm_calls=int(llm_meta.get("llm_calls", 0)),
            llm_duration_ms=llm_meta.get("duration_ms"),
        )

    def _scan_with_langchain(self, expenses, force_refresh: bool = False) -> tuple[list[tuple], str, dict]:
        from langchain_core.messages import HumanMessage, SystemMessage

        configure_logging()

        tx_lines = []
        for e in expenses:
            unit = float(e.amount / e.quantity) if e.quantity else float(e.amount)
            name = e.item.name if e.item else e.merchant or "Item"
            cat = e.category.name if e.category else ""
            tx_lines.append(
                f"- id={e.id} item={name!r} category={cat!r} paid_total={float(e.amount)} "
                f"unit_price={unit} date={e.spent_on}"
            )

        cache_payload = "|".join(tx_lines) + f"|{self.country.code}|{self.settings.llm_provider}"
        cache_key = make_cache_key("deal_scan", cache_payload)

        system_text = """You are a deal-hunting agent. ONE response for ALL transactions below.
For each expense id return up to 3 deals (not 4) where price <= unit_price.
Use local retailers for the country. Keep URLs short and plausible."""

        human_text = f"""Country: {self.country.name} ({self.country.code})
Currency: {self.country.currency}
Retailers: {', '.join(self.country.sample_retailers[:5])}

Transactions:
{chr(10).join(tx_lines)}"""

        messages = [SystemMessage(content=system_text), HumanMessage(content=human_text)]

        batch, meta = invoke_structured(
            self.settings,
            purpose="deal_scan",
            output_model=_BatchScanLLM,
            messages=messages,
            cache_key=cache_key,
            use_cache=not force_refresh,
        )

        exp_map = {e.id: e for e in expenses}
        seen: set[int] = set()
        out: list[tuple] = []
        for r in batch.results:
            exp = exp_map.get(r.expense_id)
            if not exp:
                continue
            seen.add(exp.id)
            out.append((exp, r.matching_deals, r.agent_note))
        for e in expenses:
            if e.id not in seen:
                out.append((e, [], None))
        return out, batch.summary, meta

    def _scan_fallback(self, expenses) -> list[tuple]:
        rng = random.Random(42)
        out: list[tuple] = []
        for e in expenses:
            unit = float(e.amount / e.quantity) if e.quantity else float(e.amount)
            name = e.item.name if e.item else e.merchant or "Item"
            offers: list[_DealOfferLLM] = []
            for i, retailer in enumerate(self.country.sample_retailers[:4]):
                discount = rng.uniform(0.0, 0.18)
                price = round(unit * (1 - discount), 2)
                if price <= unit:
                    slug = name.lower().replace(" ", "-")[:40]
                    domain = retailer.lower().replace(" ", "").replace("'", "")
                    offers.append(
                        _DealOfferLLM(
                            retailer=retailer,
                            store_name=f"{retailer} — {self.country.name}",
                            website_url=f"https://www.{domain}.com/search?q={slug}",
                            price=price,
                            currency=self.country.currency,
                            address_or_region=self.country.name,
                            notes="Configure Gemini/OpenAI API key in Global Settings for live deal intelligence.",
                        )
                    )
            offers.sort(key=lambda o: o.price)
            note = "Fallback mode — add your LLM API key in Global Settings for AI-powered deals."
            out.append((e, offers[:4], note))
        return out

    def _to_detail(self, offer: _DealOfferLLM, unit_paid: Decimal) -> DealOfferDetail:
        price = Decimal(str(offer.price)).quantize(Decimal("0.01"))
        return DealOfferDetail(
            retailer=offer.retailer,
            store_name=offer.store_name,
            website_url=offer.website_url,
            price=price,
            currency=offer.currency,
            address_or_region=offer.address_or_region,
            notes=offer.notes,
            meets_target=price <= unit_paid,
        )

    @staticmethod
    def _fmt(val: Decimal) -> str:
        return f"{float(val):,.2f}"
