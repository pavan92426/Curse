"""LLM vision extraction — rate-limited, cached, resized images."""

from __future__ import annotations

import base64
import io
import logging
from pathlib import Path

from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.config import get_settings
from app.schemas.import_schema import ExtractedExpenseRow
from app.services.llm_gateway import (
    LLMRateLimitError,
    cache_key_for_file,
    cache_key_for_files,
    configure_logging,
    invoke_structured,
)
from app.repositories.category_repository import CategoryRepository
from app.services.category_mapper import map_category_name_logged
from app.services.settings_service import SettingsService

logger = logging.getLogger("smartspend.llm")

VISION_PROMPT_BASE = """Extract purchase line items from receipt/invoice images or document pages.
Return JSON only via the schema. One API response for all pages or images shown.
When multiple images are attached, each image is a separate receipt — you MUST return one receipts[] entry per image, in order.
Each receipts[] entry must include source_image (filename), merchant, and all line_items from that image.
For a single file with multiple pages, use one receipts[] entry with combined line_items.
Rules per line item: amount, spent_on (YYYY-MM-DD), item_name, merchant, category_name, notes, confidence 0-1.
For each line item set category_name to the best matching budget category (required when possible).
Skip subtotal/tax/tip lines. Max 30 line items per receipt."""


class _VisionLineItem(BaseModel):
    amount: float = Field(gt=0)
    spent_on: str = Field(description="ISO date YYYY-MM-DD")
    item_name: str | None = None
    category_name: str | None = None
    merchant: str | None = None
    notes: str | None = None
    quantity: float = 1.0
    confidence: float = Field(default=0.85, ge=0, le=1)


class _VisionReceipt(BaseModel):
    source_image: str | None = Field(
        default=None,
        description="Filename of the receipt image this block came from",
    )
    merchant: str | None = None
    line_items: list[_VisionLineItem] = Field(default_factory=list)


class _VisionExtractResult(BaseModel):
    merchant: str | None = None
    currency_hint: str | None = None
    line_items: list[_VisionLineItem] = Field(default_factory=list)
    receipts: list[_VisionReceipt] = Field(default_factory=list)


class VisionImportExtractor:
    def __init__(self, db: Session):
        self.db = db
        self.settings_row = SettingsService(db).get_raw()
        self._category_names = [c.name for c in CategoryRepository(db).list_all()]
        self._last_meta: dict = {"llm_calls": 0, "llm_cached": False, "llm_duration_ms": None}

    def _vision_prompt(self) -> str:
        if self._category_names:
            cats = ", ".join(self._category_names)
            return (
                f"{VISION_PROMPT_BASE}\n"
                f"Allowed category_name values (use exact spelling): {cats}."
            )
        return (
            f"{VISION_PROMPT_BASE}\n"
            "Suggested category_name values: Groceries, Dining, Transport, Utilities, "
            "Entertainment, Health, Shopping, Subscriptions."
        )

    @property
    def last_llm_meta(self) -> dict:
        return self._last_meta

    def is_available(self) -> bool:
        return bool(
            self.settings_row.llm_provider not in ("none", "")
            and self.settings_row.llm_api_key
        )

    def extract_image(self, path: Path, file_bytes: bytes | None = None) -> tuple[list[ExtractedExpenseRow], str]:
        raw = file_bytes or path.read_bytes()
        images = [self._prepare_image_b64(raw, path.suffix)]
        result = self._invoke_vision(
            images,
            path.name,
            raw,
            "vision_image",
            image_labels=[path.name],
        )
        return self._to_rows(result, max_items=30, image_labels=[path.name]), "vision_llm_image"

    def extract_images_batch(
        self, items: list[tuple[Path, bytes]]
    ) -> tuple[list[ExtractedExpenseRow], str]:
        """Send multiple receipt images in one LLM vision request."""
        if not items:
            raise ValueError("No images to extract.")
        if len(items) == 1:
            path, raw = items[0]
            return self.extract_image(path, raw)

        images_b64: list[tuple[str, str]] = []
        names: list[str] = []
        file_parts: list[tuple[bytes, str]] = []
        for path, raw in items:
            images_b64.append(self._prepare_image_b64(raw, path.suffix))
            names.append(path.name)
            file_parts.append((raw, path.name))

        label = ", ".join(names) if len(names) <= 4 else f"{len(names)} files"
        cache_key = cache_key_for_files("vision_image_v2", file_parts)
        result = self._invoke_vision(
            images_b64,
            label,
            b"",
            "vision_image",
            cache_key=cache_key,
            image_labels=names,
        )
        rows = self._to_rows(result, max_items=30 * len(items), image_labels=names)
        covered = self._covered_image_indices(result, names)
        if len(covered) < len(items):
            logger.warning(
                "llm: vision_batch partial coverage %s/%s receipts — per-image fallback",
                len(covered),
                len(items),
            )
            for idx, (path, raw) in enumerate(items):
                if idx in covered:
                    continue
                extra_rows, _ = self.extract_image(path, raw)
                rows.extend(extra_rows)
        return rows, "vision_llm_image"

    def extract_pdf(self, path: Path, file_bytes: bytes | None = None) -> tuple[list[ExtractedExpenseRow], str]:
        raw = file_bytes or path.read_bytes()
        cfg = get_settings()
        images = self._pdf_to_images_b64(path, max_pages=cfg.vision_max_pdf_pages)
        if not images:
            raise ValueError("Could not render PDF pages for vision analysis.")
        logger.info("llm: vision_pdf pages=%s (max=%s)", len(images), cfg.vision_max_pdf_pages)
        result = self._invoke_vision(images, path.name, raw, "vision_pdf", image_labels=[path.name])
        return self._to_rows(result, max_items=30, image_labels=[path.name]), "vision_llm_pdf"

    def _invoke_vision(
        self,
        images_b64: list[tuple[str, str]],
        filename: str,
        file_bytes: bytes,
        purpose: str,
        *,
        cache_key: str | None = None,
        image_labels: list[str] | None = None,
    ) -> _VisionExtractResult:
        from langchain_core.messages import HumanMessage

        configure_logging()
        if cache_key is None:
            cache_key = cache_key_for_file(purpose, file_bytes, extra=filename)

        image_count = len(images_b64)
        if image_labels and len(image_labels) == image_count:
            files_line = (
                "Files (one receipt per image, return one receipts[] entry per file in this order): "
                + ", ".join(f"{i + 1}. {name}" for i, name in enumerate(image_labels))
            )
        else:
            files_line = f"File: {filename}"
        unit = "images" if purpose == "vision_image" and image_count > 1 else "pages"

        content: list[dict] = [
            {
                "type": "text",
                "text": (
                    f"{self._vision_prompt()}\n{files_line}\n"
                    f"{unit.capitalize()} in this request: {image_count}"
                ),
            }
        ]
        for mime, b64 in images_b64:
            content.append({"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}"}})

        try:
            result, meta = invoke_structured(
                self.settings_row,
                purpose=purpose,
                output_model=_VisionExtractResult,
                messages=[HumanMessage(content=content)],
                cache_key=cache_key,
                use_cache=True,
            )
            self._last_meta = {
                "llm_calls": meta.get("llm_calls", 0),
                "llm_cached": meta.get("cached", False),
                "llm_duration_ms": meta.get("duration_ms"),
            }
            return result
        except LLMRateLimitError:
            self._last_meta = {"llm_calls": 0, "llm_cached": False, "llm_duration_ms": None}
            raise

    def _pdf_to_images_b64(self, path: Path, max_pages: int) -> list[tuple[str, str]]:
        import fitz

        out: list[tuple[str, str]] = []
        doc = fitz.open(path)
        for i, page in enumerate(doc):
            if i >= max_pages:
                break
            pix = page.get_pixmap(matrix=fitz.Matrix(1.5, 1.5))
            png_bytes = pix.tobytes("png")
            out.append(self._shrink_image_b64(png_bytes, ".png"))
        doc.close()
        return out

    def _prepare_image_b64(self, raw: bytes, suffix: str) -> tuple[str, str]:
        mime = {
            ".png": "image/png",
            ".jpg": "image/jpeg",
            ".jpeg": "image/jpeg",
            ".webp": "image/webp",
        }.get(suffix.lower(), "image/jpeg")
        return self._shrink_image_b64(raw, suffix if suffix.startswith(".") else f".{suffix}")

    def _shrink_image_b64(self, image_bytes: bytes, suffix: str) -> tuple[str, str]:
        """Downscale large images to cut tokens and avoid multi-request 429s."""
        from PIL import Image

        cfg = get_settings()
        mime = "image/jpeg"
        img = Image.open(io.BytesIO(image_bytes))
        if img.mode not in ("RGB", "L"):
            img = img.convert("RGB")
        w, h = img.size
        pixels = w * h
        if pixels > cfg.vision_max_image_pixels:
            scale = (cfg.vision_max_image_pixels / pixels) ** 0.5
            img = img.resize((int(w * scale), int(h * scale)), Image.Resampling.LANCZOS)
            logger.info("llm: vision_resize %sx%s -> %sx%s", w, h, img.size[0], img.size[1])
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=85, optimize=True)
        return mime, base64.b64encode(buf.getvalue()).decode("ascii")

    def _covered_image_indices(self, result: _VisionExtractResult, names: list[str]) -> set[int]:
        """Which uploaded images returned at least one line item."""
        covered: set[int] = set()
        receipts = result.receipts
        if not receipts and result.line_items:
            covered.add(0)
            return covered

        for receipt_index, receipt in enumerate(receipts):
            if not receipt.line_items:
                continue
            matched = self._match_receipt_index(receipt, names, receipt_index)
            if matched is not None:
                covered.add(matched)
        return covered

    @staticmethod
    def _match_receipt_index(receipt: _VisionReceipt, names: list[str], fallback_index: int) -> int | None:
        source = (receipt.source_image or "").strip()
        if source:
            for idx, name in enumerate(names):
                if source == name or name in source or source in name:
                    return idx
        if fallback_index < len(names):
            return fallback_index
        return None

    def _iter_receipt_blocks(
        self,
        result: _VisionExtractResult,
        image_labels: list[str] | None,
    ) -> list[tuple[str | None, str | None, list[_VisionLineItem]]]:
        """Normalize legacy flat line_items and new receipts[] into a flat iteration."""
        if result.receipts:
            blocks: list[tuple[str | None, str | None, list[_VisionLineItem]]] = []
            for idx, receipt in enumerate(result.receipts):
                source = receipt.source_image
                if not source and image_labels and idx < len(image_labels):
                    source = image_labels[idx]
                blocks.append((source, receipt.merchant, receipt.line_items))
            return blocks

        if result.line_items:
            source = image_labels[0] if image_labels else None
            return [(source, result.merchant, result.line_items)]
        return []

    def _to_rows(
        self,
        result: _VisionExtractResult,
        max_items: int = 30,
        image_labels: list[str] | None = None,
    ) -> list[ExtractedExpenseRow]:
        from datetime import date
        from decimal import Decimal

        from app.services.import_parsers import parse_date

        rows: list[ExtractedExpenseRow] = []
        total = 0
        for source_file, block_merchant, line_items in self._iter_receipt_blocks(result, image_labels):
            default_merchant = block_merchant or result.merchant
            for item in line_items:
                if total >= max_items:
                    break
                spent = parse_date(item.spent_on) or date.today()
                category = map_category_name_logged(
                    item.category_name,
                    known_categories=self._category_names,
                )
                rows.append(
                    ExtractedExpenseRow(
                        amount=Decimal(str(item.amount)).quantize(Decimal("0.01")),
                        spent_on=spent,
                        item_name=item.item_name,
                        category_name=category,
                        merchant=item.merchant or default_merchant,
                        notes=item.notes,
                        quantity=Decimal(str(item.quantity or 1)).quantize(Decimal("0.001")),
                        confidence=item.confidence,
                        source_file=source_file,
                    )
                )
                total += 1
            if total >= max_items:
                break
        if not rows:
            raise ValueError("Vision model found no line items. Try Classic mode or a clearer photo.")
        return rows
