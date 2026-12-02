"""POST /ocr/scan: read a photo or PDF of a medical document.

Returns the recognised text plus filing suggestions. Nothing is stored and the
text never reaches the logs or the audit trail; the patient reviews the result
and saves the file through POST /documents/upload.
"""
from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel

from app.audit.logger import write_audit_log
from app.auth.dependencies import RequestContext, get_request_context
from app.documents.router import MAX_FILE_SIZE, sniff_mime_type
from app.ocr import engine
from app.ocr.extract import extract
from app.security import rate_limit

router = APIRouter(prefix="/ocr", tags=["ocr"])
OCR_SCAN = rate_limit.configured("ocr_scan", 60, 60 * 60)
limit_scan = rate_limit.limited(OCR_SCAN)


class PageOut(BaseModel):
    number: int
    text: str
    confidence: float | None
    source: str


class SuggestionOut(BaseModel):
    category: str | None
    document_type: str | None
    document_date: date | None
    specialty: str | None
    issuer: str | None
    doctor: str | None
    matched_keywords: list[str]


class LabValueOut(BaseModel):
    name: str
    value: str
    unit: str | None
    reference: str | None
    flag: str | None


class ScanResponse(BaseModel):
    engine: str
    languages: str
    duration_ms: int
    mime_type: str
    confidence: float | None
    text: str
    pages: list[PageOut]
    suggestion: SuggestionOut
    lab_values: list[LabValueOut]
    medications: list[str]


@router.get("/status")
async def ocr_status(ctx: RequestContext = Depends(get_request_context)) -> dict:
    """Whether scanning is available on this server (Tesseract installed)."""
    return {"available": engine.tesseract_path() is not None, "languages": engine.LANGUAGES}


@router.post("/scan", response_model=ScanResponse, dependencies=[Depends(limit_scan)])
async def scan_document(
    file: UploadFile = File(...),
    ctx: RequestContext = Depends(get_request_context),
) -> ScanResponse:
    async def audit(outcome: str, extra: dict | None = None) -> None:
        await write_audit_log(
            ctx.db,
            actor_user_id=ctx.user_id,
            subject_patient_id=ctx.user_id,
            action="ocr_scan",
            resource_type="document_scan",
            resource_id=None,
            outcome=outcome,
            metadata={"outcome": outcome, **(extra or {})},
        )
        await ctx.db.commit()

    content = await file.read(MAX_FILE_SIZE + 1)
    # audit_logs.outcome allows success/denied/failure only; the reason says why.
    if not content:
        await audit("failure", {"reason": "empty_file"})
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "The file is empty.")
    if len(content) > MAX_FILE_SIZE:
        await audit("failure", {"reason": "too_large"})
        raise HTTPException(
            status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "The file exceeds the 10 MB limit."
        )
    mime_type = sniff_mime_type(content[:16])
    if mime_type is None:
        await audit("failure", {"reason": "unsupported_type"})
        raise HTTPException(
            status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            "Unsupported or corrupt file. Only PDF, JPEG and PNG are accepted.",
        )

    try:
        result = await run_in_threadpool(engine.run, content, mime_type)
    except engine.OcrUnavailable:
        await audit("failure", {"reason": "engine_unavailable"})
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "Document scanning is not available."
        )
    except engine.OcrError:
        await audit("failure", {"reason": "unreadable"})
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "The file could not be read. Try a sharper photo or another file.",
        )

    extraction = extract(result.text)
    await audit(
        "success",
        {
            "mime_type": mime_type,
            "pages": len(result.pages),
            "duration_ms": result.duration_ms,
            "suggested_type": extraction.suggestion.document_type,
        },
    )
    return ScanResponse(
        engine=result.engine,
        languages=result.languages,
        duration_ms=result.duration_ms,
        mime_type=mime_type,
        confidence=result.confidence,
        text=result.text,
        pages=[PageOut(**vars(p)) for p in result.pages],
        suggestion=SuggestionOut(**vars(extraction.suggestion)),
        lab_values=[LabValueOut(**vars(v)) for v in extraction.lab_values],
        medications=extraction.medications,
    )
