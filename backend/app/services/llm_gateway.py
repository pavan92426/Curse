"""Central LLM access: rate limiting, caching, retries, and structured logging."""

from __future__ import annotations

import hashlib
import json
import logging
import threading
import time
from typing import Any, TypeVar

from pydantic import BaseModel

from app.config import get_settings
from app.models.app_settings import AppSettings

logger = logging.getLogger("smartspend.llm")

T = TypeVar("T", bound=BaseModel)

_lock = threading.Lock()
_last_call_at = 0.0
_cache: dict[str, tuple[float, Any]] = {}
_llm_instances: dict[str, Any] = {}


class LLMRateLimitError(Exception):
    """Gemini/OpenAI quota exhausted after retries."""

    def __init__(self, message: str, purpose: str):
        super().__init__(message)
        self.purpose = purpose


class LLMApiKeyError(Exception):
    """Invalid, missing, or expired provider API key."""

    def __init__(self, message: str, purpose: str):
        super().__init__(message)
        self.purpose = purpose


def configure_logging(level: int = logging.INFO) -> None:
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(
            logging.Formatter("%(asctime)s | %(levelname)s | %(name)s | %(message)s")
        )
        logger.addHandler(handler)
    logger.setLevel(level)


def _cache_get(key: str) -> Any | None:
    settings = get_settings()
    entry = _cache.get(key)
    if not entry:
        return None
    expires_at, value = entry
    if time.time() > expires_at:
        _cache.pop(key, None)
        logger.debug("llm: cache_expired key=%s", key[:48])
        return None
    logger.info("llm: cache_hit key=%s purpose=%s", key[:48], value.get("purpose", "?"))
    return value.get("data")


def _cache_set(key: str, purpose: str, data: Any) -> None:
    settings = get_settings()
    _cache[key] = (time.time() + settings.llm_cache_ttl_seconds, {"purpose": purpose, "data": data})
    logger.info("llm: cache_store key=%s purpose=%s ttl=%ss", key[:48], purpose, settings.llm_cache_ttl_seconds)


def make_cache_key(purpose: str, payload: str) -> str:
    digest = hashlib.sha256(payload.encode("utf-8")).hexdigest()[:24]
    return f"{purpose}:{digest}"


def _api_key_fingerprint(api_key: str | None) -> str:
    if not api_key:
        return "none"
    return hashlib.sha256(api_key.encode("utf-8")).hexdigest()[:12]


def invalidate_llm_clients(*, clear_response_cache: bool = False) -> None:
    """Drop cached LangChain clients (e.g. after API key change in Global Settings)."""
    removed = len(_llm_instances)
    _llm_instances.clear()
    if clear_response_cache:
        _cache.clear()
    logger.info(
        "llm: clients_invalidated count=%s clear_response_cache=%s",
        removed,
        clear_response_cache,
    )


def _rate_limit_wait() -> None:
    global _last_call_at
    settings = get_settings()
    with _lock:
        now = time.time()
        gap = now - _last_call_at
        wait = settings.llm_min_interval_seconds - gap
        if wait > 0:
            logger.info("llm: rate_limit_wait sleeping=%.2fs (min_interval=%.2fs)", wait, settings.llm_min_interval_seconds)
            time.sleep(wait)
        _last_call_at = time.time()


def get_chat_model(settings_row: AppSettings):
    """Reuse one client per provider+model (avoids connection churn)."""
    provider = settings_row.llm_provider.lower()
    model = settings_row.llm_model or {
        "gemini": "gemini-3.5-flash",
        "openai": "gpt-4o-mini",
        "anthropic": "claude-3-5-haiku-latest",
    }.get(provider, "gemini-3.5-flash")
    api_key = settings_row.llm_api_key
    key = f"{provider}:{model}:{_api_key_fingerprint(api_key)}"
    if key in _llm_instances:
        return _llm_instances[key]
    if provider == "gemini":
        from langchain_google_genai import ChatGoogleGenerativeAI

        llm = ChatGoogleGenerativeAI(model=model, google_api_key=api_key, temperature=0.15)
    elif provider == "openai":
        from langchain_openai import ChatOpenAI

        llm = ChatOpenAI(model=model, api_key=api_key, temperature=0.15)
    elif provider == "anthropic":
        from langchain_anthropic import ChatAnthropic

        llm = ChatAnthropic(model=model, api_key=api_key, temperature=0.15)
    else:
        raise ValueError(f"Unsupported LLM provider: {provider}")

    _llm_instances[key] = llm
    logger.info("llm: client_created provider=%s model=%s", provider, model)
    return llm


def _is_rate_limit_error(exc: BaseException) -> bool:
    msg = str(exc).lower()
    return any(
        token in msg
        for token in ("429", "resource exhausted", "quota", "rate limit", "too many requests")
    )


def _is_quota_exhausted_error(exc: BaseException) -> bool:
    """Daily/billing quota — retrying immediately will not help."""
    msg = str(exc).lower()
    return any(
        token in msg
        for token in (
            "exceeded your current quota",
            "check your plan and billing",
            "quota exceeded for metric",
            "resource has been exhausted",
            "billing",
            "per day",
            "daily quota",
        )
    )


def _is_retryable_rate_limit(exc: BaseException) -> bool:
    """Short RPM/TPM bursts may clear after backoff; plan quota will not."""
    return _is_rate_limit_error(exc) and not _is_quota_exhausted_error(exc)


def _is_api_key_error(exc: BaseException) -> bool:
    msg = str(exc).lower()
    return any(
        token in msg
        for token in (
            "invalid api key",
            "api key not valid",
            "api key expired",
            "api key invalid",
            "api_key_invalid",
            "permission denied",
            "unauthorized",
            "authentication failed",
        )
    )


def _sanitize_content_for_log(content: Any) -> Any:
    """Log-safe message body: full text, image parts summarized (no base64 dump)."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[Any] = []
        for part in content:
            if not isinstance(part, dict):
                parts.append(str(part)[:500])
                continue
            part_type = part.get("type", "?")
            if part_type == "text":
                parts.append({"type": "text", "text": part.get("text", "")})
                continue
            if part_type == "image_url":
                url = (part.get("image_url") or {}).get("url", "")
                if isinstance(url, str) and url.startswith("data:"):
                    header, _, b64 = url.partition(",")
                    parts.append(
                        {
                            "type": "image_url",
                            "data_uri_header": header[:80],
                            "base64_chars": len(b64),
                        }
                    )
                else:
                    url_s = str(url)
                    parts.append(
                        {
                            "type": "image_url",
                            "url": url_s if len(url_s) <= 200 else f"{url_s[:200]}…",
                        }
                    )
                continue
            parts.append({"type": part_type, "keys": list(part.keys())})
        return parts
    return str(content)[:4000]


def _log_prompt_messages(purpose: str, messages: list) -> None:
    """Print the full text prompt sent to Gemini (images summarized)."""
    serialized: list[dict[str, Any]] = []
    for i, msg in enumerate(messages):
        role = getattr(msg, "type", None) or getattr(msg, "role", None) or type(msg).__name__
        content = _sanitize_content_for_log(getattr(msg, "content", msg))
        serialized.append({"index": i, "role": role, "content": content})
    logger.info(
        "llm: prompt purpose=%s\n%s",
        purpose,
        json.dumps(serialized, ensure_ascii=False, indent=2),
    )


def _log_structured_response(purpose: str, result: BaseModel, *, cached: bool = False) -> None:
    """Print the structured JSON returned by the LLM (or served from cache)."""
    payload = result.model_dump(mode="json")
    logger.info(
        "llm: response purpose=%s source=%s\n%s",
        purpose,
        "cache" if cached else "live",
        json.dumps(payload, ensure_ascii=False, indent=2),
    )


def invoke_structured(
    settings_row: AppSettings,
    purpose: str,
    output_model: type[T],
    messages: list,
    cache_key: str | None = None,
    use_cache: bool = True,
) -> tuple[T, dict[str, Any]]:
    """
    Single structured LLM call with cache, rate limit, retry, and metadata for logs.
    Returns (parsed_result, meta) where meta includes cached, duration_ms, attempts.
    """
    configure_logging()
    settings = get_settings()
    meta: dict[str, Any] = {
        "purpose": purpose,
        "provider": settings_row.llm_provider,
        "cached": False,
        "llm_calls": 0,
        "attempts": 0,
        "duration_ms": 0,
    }

    if cache_key and use_cache:
        hit = _cache_get(cache_key)
        if hit is not None:
            meta["cached"] = True
            meta["llm_calls"] = 0
            logger.info("llm: skip_api_call purpose=%s (cached)", purpose)
            validated = output_model.model_validate(hit)
            _log_structured_response(purpose, validated, cached=True)
            return validated, meta

    llm = get_chat_model(settings_row)
    structured = llm.with_structured_output(output_model)
    _log_prompt_messages(purpose, messages)

    last_error: BaseException | None = None
    t0 = time.perf_counter()

    for attempt in range(1, settings.llm_max_retries + 1):
        meta["attempts"] = attempt
        try:
            _rate_limit_wait()
            logger.info(
                "llm: call_start purpose=%s provider=%s attempt=%s/%s",
                purpose,
                settings_row.llm_provider,
                attempt,
                settings.llm_max_retries,
            )
            result: T = structured.invoke(messages)
            meta["llm_calls"] = 1
            meta["duration_ms"] = int((time.perf_counter() - t0) * 1000)
            _log_structured_response(purpose, result, cached=False)
            logger.info(
                "llm: call_ok purpose=%s duration_ms=%s",
                purpose,
                meta["duration_ms"],
            )
            if cache_key and use_cache:
                _cache_set(cache_key, purpose, result.model_dump())
            return result, meta
        except Exception as e:
            last_error = e
            meta["duration_ms"] = int((time.perf_counter() - t0) * 1000)
            if _is_quota_exhausted_error(e):
                logger.warning(
                    "llm: quota_exhausted purpose=%s attempt=%s (no retry) error=%s",
                    purpose,
                    attempt,
                    str(e)[:200],
                )
                break
            if _is_retryable_rate_limit(e) and attempt < settings.llm_max_retries:
                wait = min(60.0, settings.llm_retry_base_seconds * (2 ** (attempt - 1)))
                logger.warning(
                    "llm: rate_limited purpose=%s attempt=%s wait=%.1fs error=%s",
                    purpose,
                    attempt,
                    wait,
                    str(e)[:200],
                )
                time.sleep(wait)
                continue
            logger.warning(
                "llm: call_failed purpose=%s attempt=%s duration_ms=%s error=%s",
                purpose,
                attempt,
                meta["duration_ms"],
                str(e)[:300],
            )
            break

    if last_error and not _is_rate_limit_error(last_error):
        logger.exception("llm: call_failed purpose=%s", purpose, exc_info=last_error)

    if last_error and _is_rate_limit_error(last_error):
        if _is_quota_exhausted_error(last_error):
            raise LLMRateLimitError(
                f"Gemini project quota exhausted ({purpose}). This is enforced per Google Cloud "
                "project (not per app session). Check usage in Google AI Studio, enable billing, "
                "or wait for the daily reset (midnight Pacific). Use Classic import mode meanwhile.",
                purpose,
            ) from last_error
        raise LLMRateLimitError(
            f"LLM rate limit ({purpose}). Wait a minute or use Classic/fallback mode. "
            f"Details: {last_error}",
            purpose,
        ) from last_error
    if last_error and _is_api_key_error(last_error):
        raise LLMApiKeyError(
            "Invalid or expired API key. Renew it at Google AI Studio / your provider console, "
            "then update Global Settings. If you changed GOOGLE_API_KEY in .env, save an empty "
            "API key in Global Settings once to reload from .env.",
            purpose,
        ) from last_error
    raise last_error or RuntimeError(f"LLM call failed: {purpose}")


def cache_key_for_file(purpose: str, file_bytes: bytes, extra: str = "") -> str:
    h = hashlib.sha256(file_bytes).hexdigest()
    return make_cache_key(purpose, f"{h}:{extra}")


def cache_key_for_files(purpose: str, files: list[tuple[bytes, str]]) -> str:
    """Stable cache key for a multi-file vision request (order-sensitive)."""
    h = hashlib.sha256()
    for raw, name in files:
        h.update(name.encode("utf-8"))
        h.update(b"\0")
        h.update(raw)
        h.update(b"\0")
    return make_cache_key(purpose, f"batch:{h.hexdigest()}")


def invalidate_file_cache(file_bytes: bytes, filename: str = "") -> int:
    """Clear vision import cache for a file. Returns number of entries removed."""
    removed = 0
    for prefix in ("vision_image", "vision_pdf"):
        key = cache_key_for_file(prefix, file_bytes, extra=filename)
        if key in _cache:
            _cache.pop(key, None)
            removed += 1
            logger.info("llm: cache_invalidate key=%s", key[:48])
    return removed


def invalidate_files_cache(files: list[tuple[bytes, str]]) -> int:
    """Clear per-file and combined batch vision cache entries."""
    removed = 0
    for raw, name in files:
        removed += invalidate_file_cache(raw, name)
    if len(files) > 1:
        for prefix in ("vision_image", "vision_image_v2", "vision_pdf"):
            key = cache_key_for_files(prefix, files)
            if key in _cache:
                _cache.pop(key, None)
                removed += 1
                logger.info("llm: cache_invalidate key=%s", key[:48])
    return removed
