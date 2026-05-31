"""Data-driven spending analysis with optional LLM narrative synthesis."""

from __future__ import annotations

import json
import logging
from decimal import Decimal

from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.category import Category
from app.models.expense import Expense
from app.schemas.advisor import AdvisorInsight, AdvisorReport
from app.schemas.analytics import CategoryTrend, DeepAnalytics, OutlierTransaction
from app.services.analytics_service import AnalyticsService
from app.services.llm_gateway import invoke_structured, make_cache_key
from app.services.settings_service import SettingsService

logger = logging.getLogger("smartspend.advisor")


class _AdvisorNarrativeLLM(BaseModel):
    headline: str = Field(description="One-line money health summary with a specific number")
    summary: str = Field(
        description="2-3 sentences referencing actual categories, amounts, and trends from the data"
    )


class AdvisorService:
    def __init__(self, db: Session):
        self.db = db
        self.analytics = AnalyticsService(db)

    def report(self, period: str) -> AdvisorReport:
        summary = self.analytics.summary(period)
        cfg = SettingsService(self.db).get()
        spent = summary.total_spend
        income = cfg.monthly_income
        budget = cfg.monthly_budget
        net = income - spent
        savings_rate = float(net / income * 100) if income > 0 else 0.0
        budget_pct = float(spent / budget * 100) if budget > 0 else 0.0
        vs_prev = summary.vs_previous_period_pct

        deep = self.analytics.deep_analysis(period, budget=budget)
        insights: list[AdvisorInsight] = []
        potential = Decimal("0")

        insights.extend(self._budget_insights(spent, budget, budget_pct))
        insights.extend(self._trend_insights(vs_prev, period, summary.top_category))
        potential += self._category_insights(summary.by_category, period, insights)
        insights.extend(self._category_shift_insights(deep.category_trends, period))
        potential += self._item_insights(summary.by_item, period, insights)
        potential += self._subscription_insights(summary.start_date, summary.end_date, period, insights)
        insights.extend(self._savings_insights(savings_rate, income, spent, net))
        insights.extend(self._spike_insights(summary.time_series))
        insights.extend(self._burn_rate_insights(deep, budget, period))
        insights.extend(self._pattern_insights(deep.spending_pattern))
        insights.extend(self._merchant_insights(deep.top_merchants, spent))
        insights.extend(self._outlier_insights(deep.outliers))
        insights.extend(self._data_quality_insights(summary.transaction_count))

        insights.sort(key=lambda i: (i.priority, -(float(i.impact_amount or 0))))

        health_score, health_label = self._health_score(
            budget_pct, savings_rate, vs_prev, summary.transaction_count
        )
        analysis_mode = "computed"
        headline, summary_text = self._narrative(
            health_label, spent, potential, summary.top_category, period, vs_prev, deep
        )

        llm_headline, llm_summary = self._try_llm_narrative(
            period, deep, summary, spent, budget, budget_pct, savings_rate, vs_prev, health_label
        )
        if llm_headline and llm_summary:
            headline, summary_text = llm_headline, llm_summary
            analysis_mode = "llm_enhanced"

        quick_wins = self._quick_wins(insights, potential, budget_pct, deep)

        return AdvisorReport(
            period=period,
            health_score=health_score,
            health_label=health_label,
            headline=headline,
            summary=summary_text,
            total_spent=spent,
            monthly_income=income,
            monthly_budget=budget,
            net_savings=net,
            savings_rate_pct=round(savings_rate, 1),
            budget_used_pct=round(budget_pct, 1),
            potential_monthly_savings=potential.quantize(Decimal("0.01")),
            vs_previous_period_pct=vs_prev,
            insights=insights[:14],
            quick_wins=quick_wins[:5],
            analysis_mode=analysis_mode,
            data_points_analyzed=summary.transaction_count,
            start_date=summary.start_date,
            end_date=summary.end_date,
            by_category=summary.by_category,
            by_item=summary.by_item,
            time_series=summary.time_series,
            deep_analytics=deep,
        )

    def _budget_insights(self, spent: Decimal, budget: Decimal, budget_pct: float) -> list[AdvisorInsight]:
        if budget <= 0:
            return []
        if budget_pct >= 100:
            over = spent - budget
            return [
                AdvisorInsight(
                    id="budget_over",
                    title="Over budget",
                    detail=(
                        f"Spent {self._fmt(spent)} vs {self._fmt(budget)} budget "
                        f"({budget_pct:.0f}% used) — {self._fmt(over)} over the limit."
                    ),
                    kind="warning",
                    priority=1,
                    impact_amount=over,
                    metric_label="Over budget",
                    metric_value=self._fmt(over),
                    cta_label="Review budgets",
                    cta_page="Global Settings",
                )
            ]
        if budget_pct >= 80:
            remaining = budget - spent
            return [
                AdvisorInsight(
                    id="budget_watch",
                    title="Budget nearly exhausted",
                    detail=f"{budget_pct:.0f}% used — {self._fmt(remaining)} remaining this period.",
                    kind="warning",
                    priority=2,
                    metric_label="Remaining",
                    metric_value=self._fmt(remaining),
                    cta_label="View dashboard",
                    cta_page="Dashboard",
                )
            ]
        remaining = budget - spent
        return [
            AdvisorInsight(
                id="budget_ok",
                title="Within budget",
                detail=f"{self._fmt(remaining)} ({100 - budget_pct:.0f}%) of budget still available.",
                kind="success",
                priority=4,
                metric_label="Remaining",
                metric_value=self._fmt(remaining),
            )
        ]

    def _trend_insights(
        self, vs_prev: float | None, period: str, top_cat: str | None
    ) -> list[AdvisorInsight]:
        if vs_prev is None:
            return []
        if vs_prev > 15:
            return [
                AdvisorInsight(
                    id="trend_up",
                    title=f"Spend up {vs_prev:.1f}% vs last {period}",
                    detail=f"Total rose {vs_prev:.1f}%. Largest category: {top_cat or 'uncategorized'}.",
                    kind="warning",
                    priority=1 if vs_prev > 30 else 2,
                    metric_label="Period change",
                    metric_value=f"+{vs_prev:.1f}%",
                )
            ]
        if vs_prev < -10:
            return [
                AdvisorInsight(
                    id="trend_down",
                    title=f"Spend down {abs(vs_prev):.1f}% vs last {period}",
                    detail=f"You spent {abs(vs_prev):.1f}% less than the previous {period}.",
                    kind="success",
                    priority=3,
                    metric_label="Period change",
                    metric_value=f"{abs(vs_prev):.1f}%",
                )
            ]
        return []

    def _category_insights(self, by_category, period: str, insights: list[AdvisorInsight]) -> Decimal:
        added = Decimal("0")
        for cat in by_category[:3]:
            if cat.percentage >= 45:
                suggested_cut = (cat.total * Decimal("0.15")).quantize(Decimal("0.01"))
                added += suggested_cut
                insights.append(
                    AdvisorInsight(
                        id=f"cat_heavy_{cat.category_id}",
                        title=f"{cat.category_name} = {cat.percentage:.0f}% of spend",
                        detail=(
                            f"{self._fmt(cat.total)} across {cat.transaction_count} transactions. "
                            f"A 15% reduction saves ~{self._fmt(suggested_cut)}/period."
                        ),
                        kind="tip",
                        priority=2,
                        impact_amount=suggested_cut,
                        metric_label="Share",
                        metric_value=f"{cat.percentage:.0f}%",
                        cta_label="See analytics",
                        cta_page="Analytics",
                    )
                )
        return added

    def _category_shift_insights(self, trends: list[CategoryTrend], period: str) -> list[AdvisorInsight]:
        insights: list[AdvisorInsight] = []
        for trend in trends:
            if trend.change_pct is None or trend.change_pct <= 20:
                continue
            if trend.previous_total <= 0:
                continue
            delta = trend.current_total - trend.previous_total
            insights.append(
                AdvisorInsight(
                    id=f"cat_shift_{trend.category_id or trend.category_name}",
                    title=f"{trend.category_name} surged {trend.change_pct:.0f}%",
                    detail=(
                        f"Up from {self._fmt(trend.previous_total)} to {self._fmt(trend.current_total)} "
                        f"(+{self._fmt(delta)}) vs last {period}."
                    ),
                    kind="warning" if trend.change_pct > 40 else "review",
                    priority=2 if trend.change_pct > 40 else 3,
                    impact_amount=delta if delta > 0 else None,
                    metric_label="Category change",
                    metric_value=f"+{trend.change_pct:.0f}%",
                )
            )
            if len(insights) >= 2:
                break
        return insights

    def _item_insights(self, by_item, period: str, insights: list[AdvisorInsight]) -> Decimal:
        added = Decimal("0")
        for item in by_item[:5]:
            if item.transaction_count >= 2 and item.unit_price_avg > Decimal("5"):
                est_save = (item.unit_price_avg * Decimal("0.12") * item.quantity_sum).quantize(
                    Decimal("0.01")
                )
                if est_save > Decimal("1"):
                    added += est_save
                    insights.append(
                        AdvisorInsight(
                            id=f"item_save_{item.item_id}",
                            title=f"Repeat buy: {item.item_name}",
                            detail=(
                                f"{item.transaction_count}× at ~{self._fmt(item.unit_price_avg)}/unit "
                                f"({self._fmt(item.total)} total). ~{self._fmt(est_save)} savings if 12% cheaper."
                            ),
                            kind="save",
                            priority=2,
                            impact_amount=est_save,
                            metric_label="Est. savings",
                            metric_value=self._fmt(est_save),
                            cta_label="Find deals",
                            cta_page="Deal Finder",
                        )
                    )
        return added

    def _subscription_insights(
        self, start: str, end: str, period: str, insights: list[AdvisorInsight]
    ) -> Decimal:
        sub_total, sub_count = self._subscription_stats(start, end)
        if sub_count < 3:
            return Decimal("0")
        est_save = (sub_total * Decimal("0.25")).quantize(Decimal("0.01"))
        insights.append(
            AdvisorInsight(
                id="subs_review",
                title=f"{sub_count} subscription charges = {self._fmt(sub_total)}",
                detail=f"Subscriptions are {self._fmt(sub_total)} this {period}. Review unused services.",
                kind="review",
                priority=2,
                impact_amount=est_save,
                metric_label="Sub spend",
                metric_value=self._fmt(sub_total),
                cta_label="View transactions",
                cta_page="Transactions",
            )
        )
        return est_save

    def _savings_insights(
        self, savings_rate: float, income: Decimal, spent: Decimal, net: Decimal
    ) -> list[AdvisorInsight]:
        if spent <= 0:
            return []
        if savings_rate < 10:
            return [
                AdvisorInsight(
                    id="low_savings",
                    title=f"Savings rate: {savings_rate:.1f}%",
                    detail=(
                        f"Only {self._fmt(net)} of {self._fmt(income)} income remains after "
                        f"{self._fmt(spent)} in expenses."
                    ),
                    kind="tip",
                    priority=2,
                    metric_label="Savings rate",
                    metric_value=f"{savings_rate:.1f}%",
                )
            ]
        if savings_rate >= 20:
            return [
                AdvisorInsight(
                    id="strong_savings",
                    title=f"Strong savings: {savings_rate:.1f}%",
                    detail=f"{self._fmt(net)} retained after spending this period.",
                    kind="success",
                    priority=4,
                    metric_label="Net saved",
                    metric_value=self._fmt(net),
                )
            ]
        return []

    def _spike_insights(self, time_series) -> list[AdvisorInsight]:
        spike = self._detect_spend_spike(time_series)
        if not spike:
            return []
        return [
            AdvisorInsight(
                id="spike_day",
                title=f"Spending spike on {spike['label']}",
                detail=f"{self._fmt(spike['total'])} that day — well above your daily average.",
                kind="review",
                priority=3,
                metric_label="Peak day",
                metric_value=spike["label"],
                cta_label="View transactions",
                cta_page="Transactions",
            )
        ]

    def _burn_rate_insights(self, deep: DeepAnalytics, budget: Decimal, period: str) -> list[AdvisorInsight]:
        burn = deep.burn_rate
        if not burn or burn.daily_avg_spend <= 0:
            return []
        insights: list[AdvisorInsight] = []
        insights.append(
            AdvisorInsight(
                id="burn_rate",
                title=f"Daily burn: {self._fmt(burn.daily_avg_spend)}/day",
                detail=(
                    f"Based on {burn.days_elapsed} days of data. "
                    f"Projected {period} total: {self._fmt(burn.projected_period_total)}."
                ),
                kind="tip",
                priority=3,
                metric_label="Daily avg",
                metric_value=self._fmt(burn.daily_avg_spend),
            )
        )
        if budget > 0 and burn.budget_runway_days is not None:
            if burn.budget_runway_days == 0:
                insights.append(
                    AdvisorInsight(
                        id="runway_zero",
                        title="Budget already exceeded at current pace",
                        detail=f"Projected finish: {burn.projected_vs_budget_pct:.0f}% of budget.",
                        kind="warning",
                        priority=1,
                        metric_label="Projected",
                        metric_value=f"{burn.projected_vs_budget_pct:.0f}%",
                    )
                )
            elif burn.budget_runway_days <= burn.days_remaining:
                insights.append(
                    AdvisorInsight(
                        id="runway_short",
                        title=f"Budget runway: ~{burn.budget_runway_days} days",
                        detail=(
                            f"At {self._fmt(burn.daily_avg_spend)}/day you'll hit the budget "
                            f"before period end ({burn.days_remaining} days left)."
                        ),
                        kind="warning",
                        priority=2,
                        metric_label="Runway",
                        metric_value=f"{burn.budget_runway_days}d",
                    )
                )
        return insights

    def _pattern_insights(self, pattern) -> list[AdvisorInsight]:
        if not pattern or pattern.weekend_premium_pct is None:
            return []
        if pattern.weekend_premium_pct <= 25:
            return []
        return [
            AdvisorInsight(
                id="weekend_premium",
                title=f"Weekends cost {pattern.weekend_premium_pct:.0f}% more per day",
                detail=(
                    f"Weekday avg {self._fmt(pattern.weekday_avg_per_day)}/day vs "
                    f"weekend {self._fmt(pattern.weekend_avg_per_day)}/day "
                    f"({self._fmt(pattern.weekend_total)} total on weekends)."
                ),
                kind="review",
                priority=3,
                metric_label="Weekend premium",
                metric_value=f"+{pattern.weekend_premium_pct:.0f}%",
            )
        ]

    def _merchant_insights(self, merchants, spent: Decimal) -> list[AdvisorInsight]:
        if not merchants or spent <= 0:
            return []
        top = merchants[0]
        if top.share_pct < 25:
            return []
        return [
            AdvisorInsight(
                id="merchant_concentration",
                title=f"{top.merchant} = {top.share_pct:.0f}% of spend",
                detail=(
                    f"{self._fmt(top.total)} across {top.transaction_count} visits. "
                    "High merchant concentration — compare alternatives."
                ),
                kind="review",
                priority=3,
                metric_label="Top merchant",
                metric_value=self._fmt(top.total),
            )
        ]

    def _outlier_insights(self, outliers: list[OutlierTransaction]) -> list[AdvisorInsight]:
        insights: list[AdvisorInsight] = []
        for outlier in outliers[:2]:
            label = outlier.merchant or outlier.item_name or "Transaction"
            insights.append(
                AdvisorInsight(
                    id=f"outlier_{outlier.expense_id}",
                    title=f"Large purchase: {self._fmt(outlier.amount)}",
                    detail=(
                        f"{label} on {outlier.spent_on} — "
                        f"{outlier.vs_period_avg:.0f}% above period average."
                    ),
                    kind="review",
                    priority=3,
                    impact_amount=outlier.amount,
                    metric_label="vs avg",
                    metric_value=f"+{outlier.vs_period_avg:.0f}%",
                    cta_label="View transactions",
                    cta_page="Transactions",
                )
            )
        return insights

    def _data_quality_insights(self, tx_count: int) -> list[AdvisorInsight]:
        if tx_count >= 3:
            return []
        return [
            AdvisorInsight(
                id="more_data",
                title="Need more data for deeper analysis",
                detail=f"Only {tx_count} transaction(s) in this period. Import or log more for trend detection.",
                kind="tip",
                priority=1,
                cta_label="Import data",
                cta_page="Import Data",
            )
        ]

    def _try_llm_narrative(
        self,
        period: str,
        deep: DeepAnalytics,
        summary,
        spent: Decimal,
        budget: Decimal,
        budget_pct: float,
        savings_rate: float,
        vs_prev: float | None,
        health_label: str,
    ) -> tuple[str | None, str | None]:
        cfg = SettingsService(self.db).get_raw()
        if cfg.llm_provider in ("none", "") or not cfg.llm_api_key:
            return None, None
        if summary.transaction_count < 3:
            return None, None

        payload = {
            "period": period,
            "health_label": health_label,
            "total_spent": float(spent),
            "budget_used_pct": budget_pct,
            "savings_rate_pct": savings_rate,
            "vs_previous_period_pct": vs_prev,
            "top_categories": [
                {"name": c.category_name, "total": float(c.current_total), "change_pct": c.change_pct}
                for c in deep.category_trends[:5]
            ],
            "top_merchants": [
                {"name": m.merchant, "total": float(m.total), "share_pct": m.share_pct}
                for m in deep.top_merchants[:3]
            ],
            "daily_burn": float(deep.burn_rate.daily_avg_spend) if deep.burn_rate else None,
            "avg_transaction": float(deep.avg_transaction),
            "outlier_count": len(deep.outliers),
            "weekend_premium_pct": (
                deep.spending_pattern.weekend_premium_pct if deep.spending_pattern else None
            ),
        }
        cache_key = make_cache_key("advisor_narrative", json.dumps(payload, sort_keys=True))
        try:
            from langchain_core.messages import HumanMessage, SystemMessage

            result, _meta = invoke_structured(
                cfg,
                "advisor_narrative",
                _AdvisorNarrativeLLM,
                [
                    SystemMessage(
                        content=(
                            "You are a personal finance analyst. Write concise, specific summaries "
                            "using ONLY the numbers provided. No generic advice. Reference actual "
                            "category names, percentages, and dollar amounts."
                        )
                    ),
                    HumanMessage(content=json.dumps(payload, indent=2)),
                ],
                cache_key=cache_key,
            )
            return result.headline, result.summary
        except Exception as exc:
            logger.warning("advisor: llm_narrative_failed error=%s", exc)
            return None, None

    def _subscription_stats(self, start: str, end: str) -> tuple[Decimal, int]:
        from datetime import date

        start_d = date.fromisoformat(start)
        end_d = date.fromisoformat(end)
        row = self.db.execute(
            select(
                func.coalesce(func.sum(Expense.amount), 0),
                func.count(Expense.id),
            )
            .join(Category, Expense.category_id == Category.id)
            .where(
                Category.name.ilike("%subscription%"),
                Expense.spent_on >= start_d,
                Expense.spent_on <= end_d,
            )
        ).one()
        return Decimal(str(row[0] or 0)), int(row[1] or 0)

    @staticmethod
    def _detect_spend_spike(series: list) -> dict | None:
        if len(series) < 3:
            return None
        totals = [float(p.total) for p in series]
        avg = sum(totals) / len(totals)
        if avg <= 0:
            return None
        best = max(series, key=lambda p: float(p.total))
        if float(best.total) >= avg * 2 and float(best.total) > 20:
            return {"label": best.label, "total": best.total}
        return None

    @staticmethod
    def _health_score(
        budget_pct: float, savings_rate: float, vs_prev: float | None, tx_count: int
    ) -> tuple[int, str]:
        score = 70
        if budget_pct <= 75:
            score += 15
        elif budget_pct > 100:
            score -= 25
        elif budget_pct > 90:
            score -= 10
        if savings_rate >= 20:
            score += 10
        elif savings_rate < 5:
            score -= 15
        if vs_prev is not None:
            if vs_prev > 25:
                score -= 15
            elif vs_prev < -10:
                score += 10
        if tx_count < 5:
            score -= 10
        score = max(0, min(100, score))
        if score >= 80:
            label = "Excellent"
        elif score >= 60:
            label = "Good"
        elif score >= 40:
            label = "Needs attention"
        else:
            label = "At risk"
        return score, label

    @staticmethod
    def _narrative(
        health_label: str,
        spent: Decimal,
        potential: Decimal,
        top_cat: str | None,
        period: str,
        vs_prev: float | None,
        deep: DeepAnalytics,
    ) -> tuple[str, str]:
        headline = f"Money health: {health_label} — {AdvisorService._fmt(spent)} spent this {period}"

        parts = [f"Analyzed {deep.unique_categories} categories across {deep.unique_merchants} merchants."]
        if vs_prev is not None:
            direction = "up" if vs_prev > 0 else "down"
            parts.append(f"Total spend is {direction} {abs(vs_prev):.1f}% vs last {period}.")
        if deep.category_trends:
            top = deep.category_trends[0]
            change = ""
            if top.change_pct is not None and top.change_pct != 0:
                change = f" ({'+' if top.change_pct > 0 else ''}{top.change_pct:.0f}% vs prior)"
            parts.append(
                f"Top category: {top.category_name} at {AdvisorService._fmt(top.current_total)} "
                f"({top.current_share_pct:.0f}% share){change}."
            )
        elif top_cat:
            parts.append(f"Largest category: {top_cat}.")
        if deep.burn_rate and deep.burn_rate.daily_avg_spend > 0:
            parts.append(f"Daily burn rate: {AdvisorService._fmt(deep.burn_rate.daily_avg_spend)}.")
        if potential > 0:
            parts.append(f"Identified ~{AdvisorService._fmt(potential)} in potential savings.")
        return headline, " ".join(parts)

    @staticmethod
    def _quick_wins(
        insights: list[AdvisorInsight], potential: Decimal, budget_pct: float, deep: DeepAnalytics
    ) -> list[str]:
        wins: list[str] = []
        if potential > 0:
            wins.append(f"Target identified savings of {AdvisorService._fmt(potential)}")
        shift = next((i for i in insights if i.id.startswith("cat_shift_")), None)
        if shift:
            wins.append(shift.title)
        if deep.outliers:
            o = deep.outliers[0]
            wins.append(f"Review {AdvisorService._fmt(o.amount)} purchase on {o.spent_on}")
        sub = next((i for i in insights if i.id == "subs_review"), None)
        if sub:
            wins.append("Audit subscription charges for unused services")
        if budget_pct > 90:
            wins.append("Reduce daily spend to extend budget runway")
        save_insights = [i for i in insights if i.kind == "save"]
        if save_insights:
            wins.append(f"Price-check repeat item: {save_insights[0].title.replace('Repeat buy: ', '')}")
        if not wins:
            wins.append("Import a bank CSV for category-level trend analysis")
            wins.append("Set category caps based on last period's totals")
        return wins

    @staticmethod
    def _fmt(val: Decimal) -> str:
        return f"${float(val):,.2f}"
