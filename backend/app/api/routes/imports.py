from pathlib import Path
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.api.deps import get_db_session
from app.api.errors import raise_http_from_exception
from app.config import get_settings
from app.schemas.import_schema import (
    ApiImportRequest,
    ImportCommitRequest,
    ImportMode,
    ImportPreviewResponse,
    ImportResult,
)
from app.services.import_service import ImportService

router = APIRouter(prefix="/imports", tags=["imports"])


async def _save_upload(file: UploadFile) -> Path:
    settings = get_settings()
    safe_name = Path(file.filename or "upload").name
    path = settings.upload_dir / f"{uuid4().hex[:10]}_{safe_name}"
    path.write_bytes(await file.read())
    return path


@router.post("/preview", response_model=ImportPreviewResponse)
async def preview_import(
    file: UploadFile = File(...),
    mode: ImportMode = Form("auto"),
    force_refresh: bool = Form(False),
    db: Session = Depends(get_db_session),
):
    """Extract transactions for review — does not save to database yet."""
    path = await _save_upload(file)
    try:
        if force_refresh:
            from app.services.llm_gateway import invalidate_file_cache

            invalidate_file_cache(path.read_bytes(), path.name)
        return ImportService(db).preview_document(path, mode)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    except Exception as e:
        raise_http_from_exception(e, context="import_preview")


@router.post("/preview-batch", response_model=ImportPreviewResponse)
async def preview_import_batch(
    files: list[UploadFile] = File(...),
    mode: ImportMode = Form("auto"),
    force_refresh: bool = Form(False),
    db: Session = Depends(get_db_session),
):
    """Extract transactions from multiple files — batches images into one LLM vision call."""
    if not files:
        raise HTTPException(400, "Upload at least one file.")
    paths: list[Path] = []
    file_parts: list[tuple[bytes, str]] = []
    for upload in files:
        path = await _save_upload(upload)
        paths.append(path)
        file_parts.append((path.read_bytes(), path.name))
    try:
        if force_refresh:
            from app.services.llm_gateway import invalidate_files_cache

            invalidate_files_cache(file_parts)
        return ImportService(db).preview_documents(paths, mode)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    except Exception as e:
        raise_http_from_exception(e, context="import_preview_batch")


@router.post("/commit", response_model=ImportResult)
def commit_import(body: ImportCommitRequest, db: Session = Depends(get_db_session)):
    """Save previewed rows to the database."""
    try:
        job_id, count = ImportService(db).commit_preview(body)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    except Exception as e:
        raise_http_from_exception(e, context="import_commit")
    return ImportResult(
        job_id=job_id,
        rows_imported=count,
        status="completed",
        message=f"Imported {count} transaction(s)",
        extraction_method=body.extraction_method,
    )


@router.post("/document", response_model=ImportResult)
async def import_document_one_step(
    file: UploadFile = File(...),
    mode: ImportMode = Form("auto"),
    db: Session = Depends(get_db_session),
):
    """Preview + commit in one call (legacy convenience)."""
    path = await _save_upload(file)
    svc = ImportService(db)
    try:
        preview = svc.preview_document(path, mode)
        job_id, count = svc.commit_preview(
            ImportCommitRequest(
                filename=preview.filename,
                source=preview.extraction_method,
                extraction_method=preview.extraction_method,
                rows=preview.rows,
            )
        )
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    return ImportResult(
        job_id=job_id,
        rows_imported=count,
        status="completed",
        message=f"Imported {count} transaction(s) via {preview.extraction_method}",
        extraction_method=preview.extraction_method,
    )


@router.post("/excel", response_model=ImportResult)
async def import_excel(file: UploadFile = File(...), db: Session = Depends(get_db_session)):
    path = await _save_upload(file)
    suffix = path.suffix.lower()
    if suffix not in (".xlsx", ".xls", ".csv"):
        raise HTTPException(400, "Upload .xlsx, .xls, or .csv")
    try:
        job_id, count = ImportService(db).import_excel(path) if suffix != ".csv" else ImportService(db).import_csv(path)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    except Exception as e:
        raise_http_from_exception(e, context="import_excel", status_code=422)
    return ImportResult(job_id=job_id, rows_imported=count, status="completed", message=f"Imported {count} rows")


@router.post("/pdf", response_model=ImportResult)
async def import_pdf(
    file: UploadFile = File(...),
    mode: ImportMode = Form("auto"),
    db: Session = Depends(get_db_session),
):
    path = await _save_upload(file)
    try:
        job_id, count = ImportService(db).import_pdf(path, mode)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    except Exception as e:
        raise_http_from_exception(e, context="import_pdf", status_code=422)

    return ImportResult(job_id=job_id, rows_imported=count, status="completed", message=f"Imported {count} rows")


@router.post("/image", response_model=ImportResult)
async def import_image(
    file: UploadFile = File(...),
    mode: ImportMode = Form("auto"),
    db: Session = Depends(get_db_session),
):
    path = await _save_upload(file)
    allowed = {".png", ".jpg", ".jpeg", ".webp", ".gif"}
    if path.suffix.lower() not in allowed:
        raise HTTPException(400, f"Allowed: {', '.join(sorted(allowed))}")
    try:
        job_id, count = ImportService(db).import_image(path, mode)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    except Exception as e:
        raise_http_from_exception(e, context="import_image", status_code=422)
    return ImportResult(
        job_id=job_id,
        rows_imported=count,
        status="completed",
        message=f"Imported {count} transaction(s)",
    )


@router.post("/api", response_model=ImportResult)
async def import_from_api(body: ApiImportRequest, db: Session = Depends(get_db_session)):
    try:
        job_id, count = await ImportService(db).import_api(body)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    except Exception as e:
        raise_http_from_exception(e, context="import_api", status_code=422)
    return ImportResult(job_id=job_id, rows_imported=count, status="completed", message=f"Synced {count} transactions")
