"""User-facing API errors in Streamlit; full tracebacks in logs."""

from __future__ import annotations

import json
import logging

import streamlit as st

from api_client import ApiError

logger = logging.getLogger("smartspend.ui")

_TECHNICAL_MARKERS = (
    "traceback",
    "file \"",
    "httpx.",
    "httpcore.",
    "langchain",
    "openai.",
    "google.api_core",
)


def _detail_from_body(body: str) -> str:
    text = (body or "").strip()
    if not text:
        return "Request failed."
    try:
        payload = json.loads(text)
    except json.JSONDecodeError:
        return text if not _looks_technical(text) else "Request failed. See server logs for details."

    detail = payload.get("detail", text)
    if isinstance(detail, list):
        parts: list[str] = []
        for item in detail:
            if isinstance(item, dict):
                loc = ".".join(str(x) for x in item.get("loc", ()))
                msg = item.get("msg", "")
                parts.append(f"{loc}: {msg}".strip(": "))
            else:
                parts.append(str(item))
        return "; ".join(p for p in parts if p) or "Validation failed."
    if isinstance(detail, dict):
        return detail.get("msg") or str(detail)
    return str(detail)


def _looks_technical(message: str) -> bool:
    lower = message.lower()
    return any(marker in lower for marker in _TECHNICAL_MARKERS)


def user_facing_message(err: Exception) -> str:
    if isinstance(err, ApiError):
        return _detail_from_body(err.message)

    name = type(err).__name__
    if "Timeout" in name:
        return "Request timed out. The server may still be processing — wait and try again."

    text = str(err).strip()
    if not text or _looks_technical(text):
        return "Something went wrong. See server logs for details."
    return text


def show_error(err: Exception) -> None:
    logger.exception("UI request failed: %s", user_facing_message(err), exc_info=err)
    st.error(user_facing_message(err))
