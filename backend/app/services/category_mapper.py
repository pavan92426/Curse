"""Map free-text category labels (LLM, receipts, banks) to app category names."""

from __future__ import annotations

import logging
import re
from difflib import get_close_matches

logger = logging.getLogger("smartspend.import")

# Synonyms / receipt wording → canonical names (aligned with seed categories)
_CATEGORY_ALIASES: dict[str, str] = {
    "grocery": "Groceries",
    "groceries": "Groceries",
    "grocery store": "Groceries",
    "supermarket": "Groceries",
    "food": "Groceries",
    "food and drink": "Groceries",
    "produce": "Groceries",
    "restaurant": "Dining",
    "dining": "Dining",
    "dine": "Dining",
    "eat out": "Dining",
    "eating out": "Dining",
    "cafe": "Dining",
    "coffee": "Dining",
    "fast food": "Dining",
    "takeout": "Dining",
    "take out": "Dining",
    "bar": "Dining",
    "transport": "Transport",
    "transportation": "Transport",
    "travel": "Transport",
    "gas": "Transport",
    "fuel": "Transport",
    "petrol": "Transport",
    "parking": "Transport",
    "taxi": "Transport",
    "uber": "Transport",
    "lyft": "Transport",
    "public transit": "Transport",
    "utility": "Utilities",
    "utilities": "Utilities",
    "bills": "Utilities",
    "electric": "Utilities",
    "electricity": "Utilities",
    "water": "Utilities",
    "internet": "Utilities",
    "phone": "Utilities",
    "entertainment": "Entertainment",
    "movies": "Entertainment",
    "games": "Entertainment",
    "music": "Entertainment",
    "health": "Health",
    "healthcare": "Health",
    "medical": "Health",
    "pharmacy": "Health",
    "medicine": "Health",
    "drugstore": "Health",
    "shopping": "Shopping",
    "retail": "Shopping",
    "clothing": "Shopping",
    "apparel": "Shopping",
    "amazon": "Shopping",
    "general merchandise": "Shopping",
    "subscription": "Subscriptions",
    "subscriptions": "Subscriptions",
    "streaming": "Subscriptions",
    "software": "Subscriptions",
    "saas": "Subscriptions",
}


def _normalize_key(name: str) -> str:
    s = name.strip().lower()
    s = re.sub(r"[_\-]+", " ", s)
    s = re.sub(r"[^\w\s]", "", s)
    return re.sub(r"\s+", " ", s).strip()


def map_category_name(
    raw: str | None,
    *,
    known_categories: list[str],
    cutoff: float = 0.55,
) -> str | None:
    """
    Resolve LLM/receipt category text to a known app category name.
    Returns None if input is empty; otherwise best match or cleaned original.
    """
    if raw is None or not str(raw).strip():
        return None

    text = str(raw).strip()
    norm = _normalize_key(text)
    known = [k for k in known_categories if k and k.strip()]
    known_set = set(known)

    # Exact match (case-insensitive)
    for name in known:
        if _normalize_key(name) == norm:
            return name

    # Static alias table
    if norm in _CATEGORY_ALIASES:
        canonical = _CATEGORY_ALIASES[norm]
        if canonical in known_set or not known:
            return canonical

    for alias, canonical in _CATEGORY_ALIASES.items():
        if len(alias) >= 4 and (alias in norm or norm in alias):
            if canonical in known_set or not known:
                return canonical

    # Fuzzy match against DB category names
    if known:
        direct = get_close_matches(text, known, n=1, cutoff=cutoff)
        if direct:
            return direct[0]
        norm_map = {_normalize_key(k): k for k in known}
        fuzzy = get_close_matches(norm, list(norm_map.keys()), n=1, cutoff=cutoff)
        if fuzzy:
            return norm_map[fuzzy[0]]

    return text


def map_category_name_logged(
    raw: str | None,
    *,
    known_categories: list[str],
) -> str | None:
    mapped = map_category_name(raw, known_categories=known_categories)
    if raw and mapped and _normalize_key(str(raw)) != _normalize_key(mapped):
        logger.info("import: category_mapped raw=%r -> %r", raw, mapped)
    return mapped
