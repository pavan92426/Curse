"""Import orchestration — auto / classic / vision pipelines with preview + commit."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from pathlib import Path

import httpx
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models.import_job import ImportJob
from app.repositories.category_repository import CategoryRepository
from app.repositories.expense_repository import ExpenseRepository
from app.repositories.item_repository import ItemRepository
from app.schemas.expense import ExpenseCreate
from app.schemas.import_schema import (
    ApiImportRequest,
    ExtractedExpenseRow,
    ImportCommitRequest,
    ImportMode,
    ImportPreviewResponse,
)
from app.services.category_mapper import map_category_name_logged
from app.services.classic_import_extractor import ClassicImportExtractor
from app.services.vision_import_extractor import VisionImportExtractor


class ImportService:
    def __init__(self, db: Session):
        self.db = db
        self.settings = get_settings()
        self.expenses = ExpenseRepository(db)
        self.categories = CategoryRepository(db)
        self.items = ItemRepository(db)
        self.classic = ClassicImportExtractor()
        self.vision = VisionImportExtractor(db)

    def preview_document(self, path: Path, mode: ImportMode = "auto") -> ImportPreviewResponse:
        kind = self._file_kind(path)
        warnings: list[str] = []
        rows: list[ExtractedExpenseRow] = []
        method = "unknown"
        llm_meta = {"llm_calls": 0, "llm_cached": False, "llm_duration_ms": None}
        raw = path.read_bytes()

        if kind in ("excel", "csv"):
            rows, method = self.classic.extract_spreadsheet(path)
        elif kind == "pdf":
            rows, method, warnings = self._extract_pdf(path, mode, raw)
            if method.startswith("vision"):
                llm_meta = self.vision.last_llm_meta
        elif kind == "image":
            rows, method, warnings = self._extract_image(path, mode, raw)
            if method.startswith("vision"):
                llm_meta = self.vision.last_llm_meta
        else:
            raise ValueError(f"Unsupported file type: {path.suffix}")

        if not rows:
            raise ValueError(
                "No transactions detected. Try **AI Vision** mode or upload a clearer file."
            )

        rows = self._normalize_row_categories(rows)

        return ImportPreviewResponse(
            filename=path.name,
            file_kind=kind,
            extraction_method=method,
            mode_requested=mode,
            rows=rows,
            warnings=warnings,
            row_count=len(rows),
            llm_cached=bool(llm_meta.get("llm_cached")),
            llm_calls=int(llm_meta.get("llm_calls", 0)),
            llm_duration_ms=llm_meta.get("llm_duration_ms"),
        )

    def preview_documents(self, paths: list[Path], mode: ImportMode = "auto") -> ImportPreviewResponse:
        if not paths:
            raise ValueError("No files uploaded.")
        if len(paths) == 1:
            return self.preview_document(paths[0], mode)

        image_paths = [p for p in paths if self._file_kind(p) == "image"]
        other_paths = [p for p in paths if self._file_kind(p) != "image"]

        previews: list[ImportPreviewResponse] = []
        if len(image_paths) > 1:
            previews.append(self._preview_images_batch(image_paths, mode))
        elif len(image_paths) == 1:
            previews.append(self.preview_document(image_paths[0], mode))

        for path in other_paths:
            previews.append(self.preview_document(path, mode))

        return self._merge_preview_responses(previews)

    def _preview_images_batch(
        self, paths: list[Path], mode: ImportMode
    ) -> ImportPreviewResponse:
        warnings: list[str] = []
        raw_items = [(p, p.read_bytes()) for p in paths]
        llm_meta = {"llm_calls": 0, "llm_cached": False, "llm_duration_ms": None}

        if mode == "classic":
            rows: list[ExtractedExpenseRow] = []
            for path, _ in raw_items:
                part_rows, _ = self.classic.extract_image(path)
                rows.extend(part_rows)
            rows = self._normalize_row_categories(rows)
            if not rows:
                raise ValueError("No transactions detected in uploaded images.")
            names = [p.name for p in paths]
            return ImportPreviewResponse(
                filename=self._batch_filename(names),
                file_kind="image",
                extraction_method="classic_image_ocr",
                mode_requested=mode,
                rows=rows,
                warnings=warnings,
                row_count=len(rows),
            )

        if mode == "vision":
            if not self.vision.is_available():
                raise ValueError("AI Vision requires an LLM API key in Global Settings.")
            rows, method = self.vision.extract_images_batch(raw_items)
            llm_meta = self.vision.last_llm_meta
            rows = self._normalize_row_categories(rows)
            names = [p.name for p in paths]
            return ImportPreviewResponse(
                filename=self._batch_filename(names),
                file_kind="image",
                extraction_method=method,
                mode_requested=mode,
                rows=rows,
                warnings=warnings,
                row_count=len(rows),
                llm_cached=bool(llm_meta.get("llm_cached")),
                llm_calls=int(llm_meta.get("llm_calls", 0)),
                llm_duration_ms=llm_meta.get("llm_duration_ms"),
            )

        method = "classic_image_ocr"
        # auto — for multiple images prefer batched vision (classic OCR often partial on photos)
        if self.vision.is_available():
            try:
                vision_rows, method = self.vision.extract_images_batch(raw_items)
                rows = vision_rows
                llm_meta = self.vision.last_llm_meta
                warnings.append(f"Auto: batched AI Vision for {len(raw_items)} image(s).")
            except Exception as e:
                warnings.append(f"Vision failed ({str(e)[:120]}); trying classic OCR per image.")
                rows = []
                for path, _ in raw_items:
                    try:
                        part_rows, method = self.classic.extract_image(path)
                        rows.extend(part_rows)
                    except Exception as classic_err:
                        warnings.append(f"{path.name}: {str(classic_err)[:100]}")
                if not rows:
                    raise ValueError(
                        "Could not read these images. Try **AI Vision** mode or upload clearer photos."
                    ) from e
        else:
            rows = []
            for path, _ in raw_items:
                try:
                    part_rows, method = self.classic.extract_image(path)
                    rows.extend(part_rows)
                except Exception as e:
                    warnings.append(f"{path.name}: classic OCR — {str(e)[:100]}")
            if not rows:
                raise ValueError(
                    "Could not read these images. Add an LLM API key for AI Vision or use clearer photos."
                )

        rows = self._normalize_row_categories(rows)
        if not rows:
            raise ValueError(
                "No transactions detected. Try **AI Vision** mode or upload clearer photos."
            )

        names = [p.name for p in paths]
        return ImportPreviewResponse(
            filename=self._batch_filename(names),
            file_kind="image",
            extraction_method=method,
            mode_requested=mode,
            rows=rows,
            warnings=warnings,
            row_count=len(rows),
            llm_cached=bool(llm_meta.get("llm_cached")),
            llm_calls=int(llm_meta.get("llm_calls", 0)),
            llm_duration_ms=llm_meta.get("llm_duration_ms"),
        )

    @staticmethod
    def _batch_filename(names: list[str]) -> str:
        if len(names) <= 3:
            return ", ".join(names)
        return f"{len(names)} files"

    @staticmethod
    def _merge_preview_responses(previews: list[ImportPreviewResponse]) -> ImportPreviewResponse:
        if len(previews) == 1:
            return previews[0]

        all_rows: list[ExtractedExpenseRow] = []
        all_warnings: list[str] = []
        methods: set[str] = set()
        filenames: list[str] = []
        file_kinds: set[str] = set()
        llm_calls = 0
        llm_cached = False
        llm_duration_ms = 0

        for preview in previews:
            all_rows.extend(preview.rows)
            all_warnings.extend(preview.warnings)
            methods.add(preview.extraction_method)
            filenames.append(preview.filename)
            file_kinds.add(preview.file_kind)
            llm_calls += preview.llm_calls
            llm_cached = llm_cached or preview.llm_cached
            if preview.llm_duration_ms:
                llm_duration_ms += preview.llm_duration_ms

        return ImportPreviewResponse(
            filename=ImportService._batch_filename(filenames),
            file_kind="mixed" if len(file_kinds) > 1 else next(iter(file_kinds)),
            extraction_method=next(iter(methods)) if len(methods) == 1 else "mixed",
            mode_requested=previews[0].mode_requested,
            rows=all_rows,
            warnings=all_warnings,
            row_count=len(all_rows),
            llm_cached=llm_cached,
            llm_calls=llm_calls,
            llm_duration_ms=llm_duration_ms or None,
        )

    def commit_preview(self, body: ImportCommitRequest) -> tuple[int, int]:
        if not body.rows:
            raise ValueError("Nothing to import — run preview first.")
        job = self._create_job(body.filename, body.source)
        try:
            count = self._import_extracted_rows(body.rows, body.source)
            self._finish_job(job, count)
            return job.id, count
        except Exception as e:
            self._finish_job(job, 0, str(e))
            raise

    def _extract_pdf(
        self, path: Path, mode: ImportMode, raw: bytes
    ) -> tuple[list[ExtractedExpenseRow], str, list[str]]:
        warnings: list[str] = []
        if mode == "vision":
            if not self.vision.is_available():
                raise ValueError("AI Vision requires an LLM API key in Global Settings.")
            return *self.vision.extract_pdf(path, raw), warnings

        if mode == "classic":
            return *self.classic.extract_pdf(path), warnings

        # auto — classic text/tables first (no LLM)
        try:
            from app.services.import_parsers import rows_from_receipt_text

            text, _ = self.classic._pdf_text_and_tables(path)
            if len(text.strip()) >= 80:
                rows = rows_from_receipt_text(text, default_merchant=path.stem)
                if rows:
                    return rows, "classic_pdf_text", warnings
        except Exception:
            pass

        if self.vision.is_available():
            try:
                rows, method = self.vision.extract_pdf(path, raw)
                warnings.append("Auto: used AI Vision only after classic PDF parse found little text.")
                return rows, method, warnings
            except Exception as e:
                warnings.append(f"Vision skipped ({str(e)[:120]}); using classic.")

        return *self.classic.extract_pdf(path), warnings

    def _extract_image(
        self, path: Path, mode: ImportMode, raw: bytes
    ) -> tuple[list[ExtractedExpenseRow], str, list[str]]:
        warnings: list[str] = []
        if mode == "vision":
            if not self.vision.is_available():
                raise ValueError("AI Vision requires an LLM API key in Global Settings.")
            return *self.vision.extract_image(path, raw), warnings

        if mode == "classic":
            return *self.classic.extract_image(path), warnings

        # auto — try free OCR before any LLM call
        try:
            rows, method = self.classic.extract_image(path)
            if rows:
                return rows, method, warnings
        except Exception as e:
            warnings.append(f"Classic OCR: {str(e)[:100]}")

        if self.vision.is_available():
            try:
                rows, method = self.vision.extract_image(path, raw)
                warnings.append("Auto: used AI Vision after classic OCR found no amounts.")
                return rows, method, warnings
            except Exception as e:
                warnings.append(f"Vision failed ({str(e)[:120]}).")

        raise ValueError(
            "Could not read this image. Install Tesseract, use **AI Vision** mode, or upload a clearer photo."
        )

    def _normalize_row_categories(
        self, rows: list[ExtractedExpenseRow]
    ) -> list[ExtractedExpenseRow]:
        known = [c.name for c in self.categories.list_all()]
        if not known:
            return rows
        out: list[ExtractedExpenseRow] = []
        for row in rows:
            mapped = map_category_name_logged(row.category_name, known_categories=known)
            if mapped != row.category_name:
                out.append(row.model_copy(update={"category_name": mapped}))
            else:
                out.append(row)
        return out

    def _resolve_category_name(self, raw: str | None) -> str | None:
        if not raw or not str(raw).strip():
            return None
        known = [c.name for c in self.categories.list_all()]
        return map_category_name_logged(raw, known_categories=known)

    def _import_extracted_rows(self, rows: list[ExtractedExpenseRow], source: str) -> int:
        count = 0
        for row in rows:
            category_id = None
            item_id = None
            category_name = self._resolve_category_name(row.category_name)
            if category_name:
                category_id = self.categories.get_or_create(category_name.strip()).id
            if row.item_name:
                item_id = self.items.get_or_create(row.item_name.strip(), category_id).id
            data = ExpenseCreate(
                amount=row.amount,
                spent_on=row.spent_on,
                merchant=row.merchant,
                notes=row.notes,
                quantity=row.quantity,
                category_id=category_id,
                item_id=item_id,
                source=source,
            )
            self.expenses.create(data, category_id, item_id)
            count += 1
        self.db.commit()
        return count

    # Legacy one-shot endpoints (delegate to preview + commit)
    def import_excel(self, file_path: Path) -> tuple[int, int]:
        preview = self.preview_document(file_path, "classic")
        return self.commit_preview(
            ImportCommitRequest(
                filename=preview.filename,
                source=preview.extraction_method,
                extraction_method=preview.extraction_method,
                rows=preview.rows,
            )
        )

    def import_csv(self, file_path: Path) -> tuple[int, int]:
        return self.import_excel(file_path)

    def import_pdf(self, file_path: Path, mode: ImportMode = "auto") -> tuple[int, int]:
        preview = self.preview_document(file_path, mode)
        return self.commit_preview(
            ImportCommitRequest(
                filename=preview.filename,
                source=preview.extraction_method,
                extraction_method=preview.extraction_method,
                rows=preview.rows,
            )
        )

    def import_image(self, file_path: Path, mode: ImportMode = "auto") -> tuple[int, int]:
        preview = self.preview_document(file_path, mode)
        return self.commit_preview(
            ImportCommitRequest(
                filename=preview.filename,
                source=preview.extraction_method,
                extraction_method=preview.extraction_method,
                rows=preview.rows,
            )
        )

    async def import_api(self, request: ApiImportRequest) -> tuple[int, int]:
        from app.services.import_parsers import parse_date, parse_decimal

        job = self._create_job(str(request.url), "api")
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                resp = await client.get(str(request.url), headers=request.headers)
                resp.raise_for_status()
                payload = resp.json()
            if not isinstance(payload, list):
                raise ValueError("API must return a JSON array of transactions")

            rows: list[ExtractedExpenseRow] = []
            for item in payload:
                if not isinstance(item, dict):
                    continue
                amount = parse_decimal(item.get(request.amount_field))
                spent = parse_date(item.get(request.date_field))
                if not amount or not spent:
                    continue
                rows.append(
                    ExtractedExpenseRow(
                        amount=amount,
                        spent_on=spent,
                        merchant=item.get(request.merchant_field) if request.merchant_field else None,
                        category_name=item.get(request.category_field)
                        if request.category_field
                        else None,
                        item_name=item.get(request.item_field) if request.item_field else None,
                        confidence=0.9,
                    )
                )
            if not rows:
                raise ValueError("No valid rows in API response.")
            count = self._import_extracted_rows(rows, "api")
            self._finish_job(job, count)
            return job.id, count
        except Exception as e:
            self._finish_job(job, 0, str(e))
            raise

    def _create_job(self, filename: str, file_type: str) -> ImportJob:
        job = ImportJob(filename=filename, file_type=file_type, status="processing")
        self.db.add(job)
        self.db.flush()
        return job

    def _finish_job(self, job: ImportJob, rows: int, error: str | None = None) -> None:
        job.rows_imported = rows
        job.status = "failed" if error else "completed"
        job.error_message = error
        job.completed_at = datetime.utcnow()
        self.db.commit()

    @staticmethod
    def _file_kind(path: Path) -> str:
        suffix = path.suffix.lower()
        if suffix in (".xlsx", ".xls"):
            return "excel"
        if suffix == ".csv":
            return "csv"
        if suffix == ".pdf":
            return "pdf"
        if suffix in (".png", ".jpg", ".jpeg", ".webp", ".gif"):
            return "image"
        raise ValueError(f"Unsupported file: {suffix}")
