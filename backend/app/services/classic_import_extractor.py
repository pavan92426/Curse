"""Non-LLM import extraction — fast, offline-friendly."""

from __future__ import annotations

import logging
from pathlib import Path

import pandas as pd

from app.config import get_settings
from app.schemas.import_schema import ExtractedExpenseRow
from app.services.import_parsers import rows_from_dataframe, rows_from_receipt_text

logger = logging.getLogger(__name__)


class ClassicImportExtractor:
    def extract_spreadsheet(self, path: Path) -> tuple[list[ExtractedExpenseRow], str]:
        suffix = path.suffix.lower()
        if suffix == ".csv":
            df = pd.read_csv(path)
            method = "classic_csv"
        else:
            df = pd.read_excel(path)
            method = "classic_excel"
        return rows_from_dataframe(df), method

    def extract_pdf(self, path: Path) -> tuple[list[ExtractedExpenseRow], str]:
        text, tables = self._pdf_text_and_tables(path)
        rows: list[ExtractedExpenseRow] = []

        if tables:
            for table in tables:
                try:
                    df = pd.DataFrame(table[1:], columns=table[0])
                    rows.extend(rows_from_dataframe(df))
                except Exception:
                    continue

        if not rows and text.strip():
            rows = rows_from_receipt_text(text, default_merchant=path.stem)
            return rows, "classic_pdf_text"

        if rows:
            return rows, "classic_pdf_tables"

        # Scanned PDF — render pages and OCR
        ocr_text = self._pdf_ocr_pages(path, max_pages=5)
        if ocr_text.strip():
            return rows_from_receipt_text(ocr_text, default_merchant=path.stem), "classic_pdf_ocr"
        raise ValueError(
            "Could not read this PDF. Try **AI Vision** mode in Import, or use a clearer scan."
        )

    def extract_image(self, path: Path) -> tuple[list[ExtractedExpenseRow], str]:
        text = self._ocr_image(path)
        rows = rows_from_receipt_text(text, default_merchant=path.stem)
        if not rows:
            raise ValueError(
                "No amounts found on this image. Use **AI Vision** mode for messy receipts."
            )
        return rows, "classic_image_ocr"

    def _pdf_text_and_tables(self, path: Path) -> tuple[str, list]:
        text_parts: list[str] = []
        tables: list = []

        # PyMuPDF — fast text extraction
        try:
            import fitz

            doc = fitz.open(path)
            for page in doc:
                text_parts.append(page.get_text() or "")
            doc.close()
        except ImportError:
            logger.debug("pymupdf not installed, using pdfplumber only")
        except Exception as e:
            logger.debug("pymupdf failed: %s", e)

        # pdfplumber — tables + fallback text
        try:
            import pdfplumber

            with pdfplumber.open(path) as pdf:
                for page in pdf.pages:
                    if not text_parts:
                        text_parts.append(page.extract_text() or "")
                    for table in page.extract_tables() or []:
                        if table and len(table) > 1:
                            tables.append(table)
        except Exception as e:
            logger.debug("pdfplumber failed: %s", e)

        return "\n".join(text_parts), tables

    def _pdf_ocr_pages(self, path: Path, max_pages: int = 5) -> str:
        try:
            import fitz
        except ImportError:
            return ""

        texts: list[str] = []
        doc = fitz.open(path)
        for i, page in enumerate(doc):
            if i >= max_pages:
                break
            pix = page.get_pixmap(matrix=fitz.Matrix(2, 2))
            img_path = path.parent / f"_ocr_page_{i}.png"
            pix.save(img_path)
            try:
                texts.append(self._ocr_image(img_path))
            finally:
                img_path.unlink(missing_ok=True)
        doc.close()
        return "\n".join(texts)

    def _ocr_image(self, path: Path) -> str:
        text = self._try_rapidocr(path)
        if text.strip():
            return text

        text = self._try_tesseract(path)
        if text.strip():
            return text

        import sys

        py = f"{sys.version_info.major}.{sys.version_info.minor}"
        raise RuntimeError(
            "Classic image OCR is not available in this environment. "
            f"(Python {py}: RapidOCR needs ≤3.12; Tesseract not found.) "
            "Use **AI Vision** mode in Import, or install Tesseract and set TESSERACT_CMD in .env."
        )

    def _try_rapidocr(self, path: Path) -> str:
        """RapidOCR — only on Python 3.12 and below (requires onnxruntime wheels)."""
        for module, cls_name in (
            ("rapidocr_onnxruntime", "RapidOCR"),
            ("rapidocr", "RapidOCR"),
        ):
            try:
                mod = __import__(module, fromlist=[cls_name])
                engine = getattr(mod, cls_name)()
                result, _ = engine(str(path))
                if result:
                    return "\n".join(line[1] for line in result)
            except ImportError:
                continue
            except Exception as e:
                logger.debug("%s OCR failed: %s", module, e)
        return ""

    def _try_tesseract(self, path: Path) -> str:
        try:
            import pytesseract
            from PIL import Image

            settings = get_settings()
            if settings.tesseract_cmd:
                pytesseract.pytesseract.tesseract_cmd = settings.tesseract_cmd
            return pytesseract.image_to_string(Image.open(path))
        except ImportError:
            return ""
        except Exception as e:
            logger.debug("Tesseract failed: %s", e)
            return ""
