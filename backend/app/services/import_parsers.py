"""Shared parsing helpers for classic and vision import pipelines."""

from __future__ import annotations

import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

import pandas as pd

from app.schemas.import_schema import ExtractedExpenseRow

DATE_FORMATS = ("%Y-%m-%d", "%m/%d/%Y", "%d/%m/%Y", "%Y/%m/%d", "%d-%m-%Y", "%d.%m.%Y")
AMOUNT_RE = re.compile(r"(?:USD|EUR|NOK|GBP|INR|kr)?\s*([\d]{1,3}(?:[,\s]\d{3})*(?:\.\d{2})?|\d+\.\d{2})")
DATE_RE = re.compile(
    r"(\d{4}-\d{2}-\d{2}|\d{1,2}[./-]\d{1,2}[./-]\d{2,4})"
)


def parse_decimal(value) -> Decimal | None:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    try:
        s = str(value).replace(",", "").replace(" ", "")
        for sym in ("$", "€", "£", "kr", "NOK", "USD", "EUR"):
            s = s.replace(sym, "")
        s = s.strip()
        if not s:
            return None
        return Decimal(s).quantize(Decimal("0.01"))
    except (InvalidOperation, ValueError):
        return None


def parse_date(value) -> date | None:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    s = str(value).strip()[:12]
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(s[: len(fmt.replace("%", "0"))], fmt).date()
        except ValueError:
            continue
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    try:
        return pd.to_datetime(value, dayfirst=True).date()
    except Exception:
        return None


def rows_from_dataframe(df: pd.DataFrame) -> list[ExtractedExpenseRow]:
    df.columns = [str(c).strip().lower() for c in df.columns]
    col_map = {
        "amount": next((c for c in df.columns if c in ("amount", "price", "total", "cost", "debit")), None),
        "date": next((c for c in df.columns if c in ("date", "spent_on", "transaction_date", "posted")), None),
        "merchant": next((c for c in df.columns if c in ("merchant", "store", "vendor", "payee")), None),
        "category": next((c for c in df.columns if c in ("category", "category_name")), None),
        "item": next(
            (c for c in df.columns if c in ("item", "item_name", "product", "description", "memo")),
            None,
        ),
        "notes": next((c for c in df.columns if c in ("notes", "memo", "reference")), None),
        "quantity": next((c for c in df.columns if c in ("quantity", "qty")), None),
    }
    if not col_map["amount"] or not col_map["date"]:
        raise ValueError(
            "Spreadsheet needs **amount** and **date** columns. "
            f"Found: {', '.join(df.columns)}"
        )

    rows: list[ExtractedExpenseRow] = []
    for _, r in df.iterrows():
        amount = parse_decimal(r[col_map["amount"]])
        spent = parse_date(r[col_map["date"]])
        if not amount or not spent:
            continue
        qty = Decimal("1")
        if col_map["quantity"] and pd.notna(r.get(col_map["quantity"])):
            q = parse_decimal(r[col_map["quantity"]])
            if q and q > 0:
                qty = q
        rows.append(
            ExtractedExpenseRow(
                amount=amount,
                spent_on=spent,
                merchant=_cell(r, col_map["merchant"]),
                category_name=_cell(r, col_map["category"]),
                item_name=_cell(r, col_map["item"]),
                notes=_cell(r, col_map["notes"]),
                quantity=qty,
                confidence=0.95,
            )
        )
    return rows


def _cell(row, col: str | None) -> str | None:
    if not col or pd.isna(row.get(col)):
        return None
    s = str(row[col]).strip()
    return s if s else None


def rows_from_receipt_text(text: str, default_merchant: str | None = None) -> list[ExtractedExpenseRow]:
    """Parse line-oriented receipt / statement text (classic path)."""
    rows: list[ExtractedExpenseRow] = []
    receipt_date: date | None = None
    merchant = default_merchant

    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        low = line.lower()
        if any(k in low for k in ("total", "subtotal", "tax", "vat", "change", "balance")) and "item" not in low:
            if "total" in low and "sub" not in low:
                continue
        dates_found = DATE_RE.findall(line)
        if dates_found and not AMOUNT_RE.search(line):
            d = parse_date(dates_found[0])
            if d:
                receipt_date = d
            continue
        if low.startswith("store") or low.startswith("merchant"):
            merchant = line.split(":", 1)[-1].strip()[:200] or merchant

        amounts = AMOUNT_RE.findall(line)
        if not amounts:
            continue
        amount = parse_decimal(amounts[-1])
        if not amount or amount <= 0:
            continue
        if amount > Decimal("50000"):
            continue

        spent = receipt_date or date.today()
        if dates_found:
            d = parse_date(dates_found[0])
            if d:
                spent = d

        item_name = AMOUNT_RE.sub("", line)
        item_name = re.sub(r"^\d+\s*x?\s*", "", item_name, flags=re.I).strip(" -|\t")[:200]
        if not item_name or len(item_name) < 2:
            item_name = "Line item"

        rows.append(
            ExtractedExpenseRow(
                amount=amount,
                spent_on=spent,
                item_name=item_name,
                merchant=merchant,
                notes=line[:500],
                confidence=0.7,
            )
        )
    return rows
