"""Map exceptions to safe API responses; log full trace server-side."""

from __future__ import annotations

import logging
from typing import NoReturn

import httpx
from fastapi import HTTPException

from app.services.llm_gateway import LLMApiKeyError, LLMRateLimitError

logger = logging.getLogger("smartspend.api")


def public_error_message(exc: BaseException) -> str:
    """Short message safe to return in HTTP detail / UI."""
    if isinstance(exc, HTTPException):
        detail = exc.detail
        if isinstance(detail, str):
            return detail
        return "Request could not be completed."

    if isinstance(exc, ValueError):
        return str(exc)

    if isinstance(exc, LLMRateLimitError):
        return str(exc)

    if isinstance(exc, LLMApiKeyError):
        return str(exc)

    if isinstance(exc, httpx.TimeoutException):
        return "The AI request timed out. Try again, use Classic import mode, or reduce file size."

    msg = str(exc).lower()
    if (
        "invalid api key" in msg
        or "api key not valid" in msg
        or "api key expired" in msg
        or "api key invalid" in msg
        or "api_key_invalid" in msg
        or "permission denied" in msg
    ):
        return (
            "Invalid or expired API key. Renew it with your provider, then update Global Settings."
        )
    if "exceeded your current quota" in msg or "check your plan and billing" in msg:
        return (
            "Gemini project quota exhausted (daily limit or billing). "
            "Check Google AI Studio usage, enable billing, or use Classic import mode."
        )
    if "429" in msg or "quota" in msg or "rate limit" in msg or "resource_exhausted" in msg:
        return "AI quota or rate limit reached. Wait a minute and try again, or use Classic mode."
    if "timeout" in msg or "timed out" in msg:
        return "The AI request timed out. Try again or use Classic mode."

    return "Request failed. See server logs for details."


def log_server_exception(exc: BaseException, *, context: str) -> None:
    logger.exception("%s failed", context, exc_info=exc)


def http_error_from_exception(exc: BaseException, *, context: str, status_code: int = 500) -> HTTPException:
    log_server_exception(exc, context=context)
    if isinstance(exc, ValueError):
        return HTTPException(422, public_error_message(exc))
    if isinstance(exc, LLMRateLimitError):
        return HTTPException(503, public_error_message(exc))
    if isinstance(exc, LLMApiKeyError):
        return HTTPException(401, public_error_message(exc))
    if isinstance(exc, httpx.TimeoutException):
        return HTTPException(504, public_error_message(exc))
    return HTTPException(status_code, public_error_message(exc))


def raise_http_from_exception(exc: BaseException, *, context: str, status_code: int = 500) -> NoReturn:
    raise http_error_from_exception(exc, context=context, status_code=status_code) from exc
