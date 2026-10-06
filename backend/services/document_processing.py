"""
Document processing orchestration service.

Wires the pure extraction logic in document_extraction.py to the
database: loads a Document by id, finds (or creates) its
text-extraction DocumentProcessingJob, manages status/timestamps
around the extraction call, and commits the result.

All database access for document processing lives in this module.
document_extraction.py has no database knowledge at all, and stays
that way -- this module is the only place that touches Document /
DocumentProcessingJob rows for extraction purposes.

This is a plain synchronous function, callable directly from a route
handler or from tests -- no background-job machinery. Extracted
document content is never logged or included in any stored error
message from this module.
"""

import logging
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy.orm import Session

from models.document import Document
from models.document_processing_job import DocumentProcessingJob
from services.document_extraction import extract_text_and_page_count
from utils.files import BACKEND_ROOT

logger = logging.getLogger(__name__)

TEXT_EXTRACTION_JOB_TYPE = "text_extraction"


class DocumentNotFoundError(Exception):
    """Raised when the requested document does not exist, or is soft-deleted."""


def _get_or_create_extraction_job(db: Session, document_id: int) -> DocumentProcessingJob:
    """
    Finds the most recent text-extraction job for this document, or
    creates a new queued one if none exists yet (e.g. if this is
    called for a document that predates the job-tracking flow, or a
    reprocessing request with no existing job row).
    """
    job = (
        db.query(DocumentProcessingJob)
        .filter(
            DocumentProcessingJob.document_id == document_id,
            DocumentProcessingJob.job_type == TEXT_EXTRACTION_JOB_TYPE,
        )
        .order_by(DocumentProcessingJob.id.desc())
        .first()
    )

    if job is None:
        job = DocumentProcessingJob(
            document_id=document_id,
            job_type=TEXT_EXTRACTION_JOB_TYPE,
            status="queued",
        )
        db.add(job)
        db.flush()

    return job


def _safe_error_message(exc: Exception) -> str:
    """
    A short, generic message safe to store in error_message and to
    ever surface to a client. Deliberately never includes str(exc) --
    some parsing-library exceptions can embed fragments of file
    content in their message, which must never end up in a stored
    error message or a log line.
    """
    return f"Processing failed: {type(exc).__name__}"


def process_document(document_id: int, db: Session) -> Document:
    """
    Processes a single document's queued text-extraction job:

    pending/queued -> processing -> completed
    pending/queued/processing -> failed (on any error)

    Raises DocumentNotFoundError if the document does not exist or is
    soft-deleted -- there is nothing to update in that case. Any other
    failure (missing file, corrupt/unsupported content, unexpected
    error) is caught, recorded as `failed` on both the Document and
    its DocumentProcessingJob, and does NOT raise -- callers should
    check the returned document's processing_status rather than rely
    on an exception for ordinary extraction failures.
    """
    document = (
        db.query(Document)
        .filter(Document.id == document_id, Document.is_deleted == False)  # noqa: E712
        .first()
    )
    if document is None:
        raise DocumentNotFoundError(f"Document {document_id} not found or deleted")

    job = _get_or_create_extraction_job(db, document_id)

    # Mark processing has started, committed immediately so this state
    # is visible even if the extraction step below takes a while.
    document.processing_status = "processing"
    job.status = "processing"
    job.started_at = datetime.now(timezone.utc)
    db.commit()

    try:
        file_path = BACKEND_ROOT / document.file_path
        if not file_path.exists():
            raise FileNotFoundError("Referenced document file does not exist on disk")

        result = extract_text_and_page_count(file_path, document.file_type)

        document.extracted_text = result.extracted_text
        document.page_count = result.page_count
        document.processing_status = "completed"

        job.status = "completed"
        job.finished_at = datetime.now(timezone.utc)
        job.error_message = None

        db.commit()
        db.refresh(document)

        logger.info(
            "Text extraction completed for document_id=%s (page_count=%s)",
            document_id,
            document.page_count,
        )
        return document

    except Exception as exc:
        db.rollback()

        # Session state on `document`/`job` may be stale after the
        # rollback; reload both before recording the failure.
        document = db.query(Document).filter(Document.id == document_id).first()
        job = _get_or_create_extraction_job(db, document_id)

        logger.error(
            "Text extraction failed for document_id=%s (error type: %s)",
            document_id,
            type(exc).__name__,
        )

        if document is not None:
            document.processing_status = "failed"

        job.status = "failed"
        job.finished_at = datetime.now(timezone.utc)
        job.error_message = _safe_error_message(exc)

        db.commit()
        if document is not None:
            db.refresh(document)

        return document