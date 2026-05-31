from datetime import date, timedelta
from decimal import Decimal
from statistics import median
import calendar

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.category import Category
from app.models.expense import Expense
from app.models.item import Item
from app.schemas.analytics import (
    AnalyticsSummary,
    BurnRateAnalysis,
    CategoryBreakdown,
    CategoryTrend,
    DeepAnalytics,
    ItemBreakdown,
    MerchantBreakdown,
    OutlierTransaction,
    PeriodSpend,
    SpendingPattern,
    TimeSeriesPoint,
)


class AnalyticsService:
  def __init__(self, db: Session):
    self.db = db

  def _period_bounds(self, period: str, ref: date | None = None) -> tuple[date, date]:
    today = ref or date.today()
    if period == "week":
      start = today - timedelta(days=today.weekday())
      return start, today
    if period == "month":
      return today.replace(day=1), today
    if period == "year":
      return today.replace(month=1, day=1), today
    raise ValueError("period must be week, month, or year")

  def _previous_bounds(self, start: date, end: date) -> tuple[date, date]:
    span = (end - start).days + 1
    prev_end = start - timedelta(days=1)
    prev_start = prev_end - timedelta(days=span - 1)
    return prev_start, prev_end

  def period_spend(self, period: str, ref: date | None = None) -> PeriodSpend:
    start, end = self._period_bounds(period, ref)
    total = self.db.scalar(
      select(func.coalesce(func.sum(Expense.amount), 0)).where(
        Expense.spent_on >= start, Expense.spent_on <= end
      )
    )
    count = self.db.scalar(
      select(func.count(Expense.id)).where(Expense.spent_on >= start, Expense.spent_on <= end)
    )
    total_d = Decimal(str(total or 0))
    count_i = int(count or 0)
    avg = total_d / count_i if count_i else Decimal("0")
    return PeriodSpend(
      period=period,
      total=total_d,
      transaction_count=count_i,
      avg_per_transaction=avg.quantize(Decimal("0.01")),
    )

  def summary(self, period: str, ref: date | None = None) -> AnalyticsSummary:
    start, end = self._period_bounds(period, ref)
    prev_start, prev_end = self._previous_bounds(start, end)

    total = Decimal(
      str(
        self.db.scalar(
          select(func.coalesce(func.sum(Expense.amount), 0)).where(
            Expense.spent_on >= start, Expense.spent_on <= end
          )
        )
        or 0
      )
    )
    count = int(
      self.db.scalar(
        select(func.count(Expense.id)).where(Expense.spent_on >= start, Expense.spent_on <= end)
      )
      or 0
    )
    prev_total = Decimal(
      str(
        self.db.scalar(
          select(func.coalesce(func.sum(Expense.amount), 0)).where(
            Expense.spent_on >= prev_start, Expense.spent_on <= prev_end
          )
        )
        or 0
      )
    )
    vs_prev = None
    if prev_total > 0:
      vs_prev = float(((total - prev_total) / prev_total) * 100)

    cat_rows = self.db.execute(
      select(
        Category.id,
        Category.name,
        func.coalesce(func.sum(Expense.amount), 0).label("total"),
        func.count(Expense.id).label("cnt"),
      )
      .select_from(Expense)
      .outerjoin(Category, Expense.category_id == Category.id)
      .where(Expense.spent_on >= start, Expense.spent_on <= end)
      .group_by(Category.id, Category.name)
      .order_by(func.sum(Expense.amount).desc())
    ).all()

    by_category: list[CategoryBreakdown] = []
    for row in cat_rows:
      cat_total = Decimal(str(row.total or 0))
      pct = float(cat_total / total * 100) if total > 0 else 0.0
      by_category.append(
        CategoryBreakdown(
          category_id=row.id,
          category_name=row.name or "Uncategorized",
          total=cat_total,
          percentage=round(pct, 1),
          transaction_count=int(row.cnt or 0),
        )
      )

    item_rows = self.db.execute(
      select(
        Item.id,
        Item.name,
        func.coalesce(func.sum(Expense.amount), 0).label("total"),
        func.coalesce(func.sum(Expense.quantity), 0).label("qty"),
        func.count(Expense.id).label("cnt"),
      )
      .select_from(Expense)
      .outerjoin(Item, Expense.item_id == Item.id)
      .where(Expense.spent_on >= start, Expense.spent_on <= end)
      .group_by(Item.id, Item.name)
      .order_by(func.sum(Expense.amount).desc())
      .limit(15)
    ).all()

    by_item: list[ItemBreakdown] = []
    for row in item_rows:
      item_total = Decimal(str(row.total or 0))
      qty = Decimal(str(row.qty or 0))
      unit_avg = (item_total / qty).quantize(Decimal("0.01")) if qty > 0 else item_total
      by_item.append(
        ItemBreakdown(
          item_id=row.id,
          item_name=row.name or "Unspecified",
          total=item_total,
          quantity_sum=qty,
          unit_price_avg=unit_avg,
          transaction_count=int(row.cnt or 0),
        )
      )

    if period == "week":
      series = self._daily_series(start, end)
    elif period == "month":
      series = self._daily_series(start, end)
    else:
      series = self._monthly_series(start, end)

    top_cat = by_category[0].category_name if by_category else None
    top_item = by_item[0].item_name if by_item else None

    return AnalyticsSummary(
      period=period,
      start_date=start.isoformat(),
      end_date=end.isoformat(),
      total_spend=total,
      transaction_count=count,
      top_category=top_cat,
      top_item=top_item,
      vs_previous_period_pct=vs_prev,
      by_category=by_category,
      by_item=by_item,
      time_series=series,
    )

  def _daily_series(self, start: date, end: date) -> list[TimeSeriesPoint]:
    rows = self.db.execute(
      select(
        Expense.spent_on,
        func.coalesce(func.sum(Expense.amount), 0),
        func.count(Expense.id),
      )
      .where(Expense.spent_on >= start, Expense.spent_on <= end)
      .group_by(Expense.spent_on)
      .order_by(Expense.spent_on)
    ).all()
    return [
      TimeSeriesPoint(
        label=r.spent_on.isoformat(),
        total=Decimal(str(r[1] or 0)),
        transaction_count=int(r[2] or 0),
      )
      for r in rows
    ]

  def _monthly_series(self, start: date, end: date) -> list[TimeSeriesPoint]:
    rows = self.db.execute(
      select(
        func.strftime("%Y-%m", Expense.spent_on),
        func.coalesce(func.sum(Expense.amount), 0),
        func.count(Expense.id),
      )
      .where(Expense.spent_on >= start, Expense.spent_on <= end)
      .group_by(func.strftime("%Y-%m", Expense.spent_on))
      .order_by(func.strftime("%Y-%m", Expense.spent_on))
    ).all()
    return [
      TimeSeriesPoint(
        label=str(r[0]),
        total=Decimal(str(r[1] or 0)),
        transaction_count=int(r[2] or 0),
      )
      for r in rows
    ]

  def deep_analysis(self, period: str, ref: date | None = None, budget: Decimal | None = None) -> DeepAnalytics:
    start, end = self._period_bounds(period, ref)
    prev_start, prev_end = self._previous_bounds(start, end)
    total = Decimal(
      str(
        self.db.scalar(
          select(func.coalesce(func.sum(Expense.amount), 0)).where(
            Expense.spent_on >= start, Expense.spent_on <= end
          )
        )
        or 0
      )
    )
    count = int(
      self.db.scalar(
        select(func.count(Expense.id)).where(Expense.spent_on >= start, Expense.spent_on <= end)
      )
      or 0
    )

    category_trends = self._category_trends(start, end, prev_start, prev_end, total)
    top_merchants = self._merchant_breakdown(start, end, total)
    outliers = self._outlier_transactions(start, end, count)
    spending_pattern = self._spending_pattern(start, end)
    burn_rate = self._burn_rate(start, end, total, budget)

    amounts = self._transaction_amounts(start, end)
    avg_tx = (total / count).quantize(Decimal("0.01")) if count else Decimal("0")
    med_tx = Decimal(str(median([float(a) for a in amounts]))).quantize(Decimal("0.01")) if amounts else Decimal("0")
    largest = max(amounts) if amounts else Decimal("0")

    unique_merchants = int(
      self.db.scalar(
        select(func.count(func.distinct(Expense.merchant))).where(
          Expense.spent_on >= start,
          Expense.spent_on <= end,
          Expense.merchant.isnot(None),
          Expense.merchant != "",
        )
      )
      or 0
    )
    unique_categories = int(
      self.db.scalar(
        select(func.count(func.distinct(Expense.category_id))).where(
          Expense.spent_on >= start, Expense.spent_on <= end, Expense.category_id.isnot(None)
        )
      )
      or 0
    )

    return DeepAnalytics(
      category_trends=category_trends,
      top_merchants=top_merchants,
      outliers=outliers,
      spending_pattern=spending_pattern,
      burn_rate=burn_rate,
      avg_transaction=avg_tx,
      median_transaction=med_tx,
      largest_transaction=largest,
      unique_merchants=unique_merchants,
      unique_categories=unique_categories,
    )

  def _category_trends(
    self,
    start: date,
    end: date,
    prev_start: date,
    prev_end: date,
    current_total: Decimal,
  ) -> list[CategoryTrend]:
    current_rows = self.db.execute(
      select(Category.id, Category.name, func.coalesce(func.sum(Expense.amount), 0))
      .select_from(Expense)
      .outerjoin(Category, Expense.category_id == Category.id)
      .where(Expense.spent_on >= start, Expense.spent_on <= end)
      .group_by(Category.id, Category.name)
    ).all()
    prev_rows = self.db.execute(
      select(Category.id, Category.name, func.coalesce(func.sum(Expense.amount), 0))
      .select_from(Expense)
      .outerjoin(Category, Expense.category_id == Category.id)
      .where(Expense.spent_on >= prev_start, Expense.spent_on <= prev_end)
      .group_by(Category.id, Category.name)
    ).all()
    prev_map = {(r[0], r[1] or "Uncategorized"): Decimal(str(r[2] or 0)) for r in prev_rows}

    trends: list[CategoryTrend] = []
    for row in current_rows:
      cat_id, cat_name, cur_raw = row[0], row[1] or "Uncategorized", Decimal(str(row[2] or 0))
      prev_total = prev_map.get((cat_id, cat_name), Decimal("0"))
      change_pct = None
      if prev_total > 0:
        change_pct = round(float((cur_raw - prev_total) / prev_total * 100), 1)
      elif cur_raw > 0:
        change_pct = 100.0
      share = float(cur_raw / current_total * 100) if current_total > 0 else 0.0
      trends.append(
        CategoryTrend(
          category_id=cat_id,
          category_name=cat_name,
          current_total=cur_raw,
          previous_total=prev_total,
          change_pct=change_pct,
          current_share_pct=round(share, 1),
        )
      )
    trends.sort(key=lambda t: float(t.current_total), reverse=True)
    return trends[:10]

  def _merchant_breakdown(self, start: date, end: date, total: Decimal) -> list[MerchantBreakdown]:
    rows = self.db.execute(
      select(
        Expense.merchant,
        func.coalesce(func.sum(Expense.amount), 0),
        func.count(Expense.id),
      )
      .where(
        Expense.spent_on >= start,
        Expense.spent_on <= end,
        Expense.merchant.isnot(None),
        Expense.merchant != "",
      )
      .group_by(Expense.merchant)
      .order_by(func.sum(Expense.amount).desc())
      .limit(8)
    ).all()
    merchants: list[MerchantBreakdown] = []
    for row in rows:
      m_total = Decimal(str(row[1] or 0))
      share = float(m_total / total * 100) if total > 0 else 0.0
      merchants.append(
        MerchantBreakdown(
          merchant=row[0],
          total=m_total,
          transaction_count=int(row[2] or 0),
          share_pct=round(share, 1),
        )
      )
    return merchants

  def _transaction_amounts(self, start: date, end: date) -> list[Decimal]:
    rows = self.db.scalars(
      select(Expense.amount).where(Expense.spent_on >= start, Expense.spent_on <= end)
    ).all()
    return [Decimal(str(r)) for r in rows]

  def _outlier_transactions(self, start: date, end: date, count: int) -> list[OutlierTransaction]:
    if count < 4:
      return []
    rows = self.db.execute(
      select(
        Expense.id,
        Expense.spent_on,
        Expense.amount,
        Expense.merchant,
        Item.name,
        Category.name,
      )
      .outerjoin(Item, Expense.item_id == Item.id)
      .outerjoin(Category, Expense.category_id == Category.id)
      .where(Expense.spent_on >= start, Expense.spent_on <= end)
      .order_by(Expense.amount.desc())
    ).all()
    amounts = [Decimal(str(r[2])) for r in rows]
    avg = sum(float(a) for a in amounts) / len(amounts)
    threshold = max(avg * 2.5, float(max(amounts)) * 0.4) if amounts else 0

    outliers: list[OutlierTransaction] = []
    for row in rows:
      amt = Decimal(str(row[2]))
      if float(amt) < threshold or float(amt) < 25:
        continue
      vs_avg = round((float(amt) / avg - 1) * 100, 1) if avg > 0 else 0.0
      outliers.append(
        OutlierTransaction(
          expense_id=int(row[0]),
          spent_on=row[1].isoformat(),
          amount=amt,
          merchant=row[3],
          item_name=row[4],
          category_name=row[5],
          vs_period_avg=vs_avg,
        )
      )
      if len(outliers) >= 5:
        break
    return outliers

  def _spending_pattern(self, start: date, end: date) -> SpendingPattern | None:
    rows = self.db.execute(
      select(Expense.spent_on, func.coalesce(func.sum(Expense.amount), 0))
      .where(Expense.spent_on >= start, Expense.spent_on <= end)
      .group_by(Expense.spent_on)
    ).all()
    if not rows:
      return None

    weekday_total = Decimal("0")
    weekend_total = Decimal("0")
    weekday_days: set[date] = set()
    weekend_days: set[date] = set()
    for spent_on, day_total in rows:
      amt = Decimal(str(day_total or 0))
      if spent_on.weekday() >= 5:
        weekend_total += amt
        weekend_days.add(spent_on)
      else:
        weekday_total += amt
        weekday_days.add(spent_on)

    wd_count = len(weekday_days) or 1
    we_count = len(weekend_days) or 1
    wd_avg = (weekday_total / wd_count).quantize(Decimal("0.01"))
    we_avg = (weekend_total / we_count).quantize(Decimal("0.01"))
    premium = None
    if float(wd_avg) > 0 and weekend_days:
      premium = round((float(we_avg) / float(wd_avg) - 1) * 100, 1)

    return SpendingPattern(
      weekday_total=weekday_total,
      weekend_total=weekend_total,
      weekday_avg_per_day=wd_avg,
      weekend_avg_per_day=we_avg,
      weekend_premium_pct=premium,
    )

  def _burn_rate(
    self, start: date, end: date, total: Decimal, budget: Decimal | None
  ) -> BurnRateAnalysis | None:
    days_elapsed = (end - start).days + 1
    if days_elapsed <= 0:
      return None
    daily_avg = (total / days_elapsed).quantize(Decimal("0.01"))

    if start.month == end.month and start.year == end.year:
      last_day = calendar.monthrange(end.year, end.month)[1]
      period_end = end.replace(day=last_day)
    elif (end - start).days <= 7:
      period_end = start + timedelta(days=6)
    else:
      period_end = end.replace(month=12, day=31)

    days_remaining = max(0, (period_end - end).days)
    period_length = (period_end - start).days + 1
    projected = (daily_avg * period_length).quantize(Decimal("0.01"))

    runway = None
    projected_vs_budget = None
    if budget and budget > 0:
      remaining_budget = budget - total
      if daily_avg > 0 and remaining_budget > 0:
        runway = int(remaining_budget / daily_avg)
      elif remaining_budget <= 0:
        runway = 0
      projected_vs_budget = round(float(projected / budget * 100), 1)

    return BurnRateAnalysis(
      daily_avg_spend=daily_avg,
      days_elapsed=days_elapsed,
      days_remaining=days_remaining,
      projected_period_total=projected,
      budget_runway_days=runway,
      projected_vs_budget_pct=projected_vs_budget,
    )
