
import logging
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, UploadFile
from sqlalchemy.orm import Session

from database import SessionLocal
from models.case import Case
from models.document import Document
from models.document_processing_job import DocumentProcessingJob
from models.user import User
from schemas.document import DocumentUploadResponse
from services.document_processing import process_document
from utils.auth import get_current_user
from utils.files import (
    ALLOWED_CONTENT_TYPES,
    BACKEND_ROOT,
    MAX_UPLOAD_SIZE_BYTES,
    UPLOAD_CHUNK_SIZE,
    generate_stored_filename,
    get_case_upload_dir,
    get_normalized_type_from_extension,
    is_valid_docx_structure,
    sanitize_original_filename,
    validate_magic_bytes,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/cases", tags=["Documents"])


# Used by the request path to obtain a request-scoped session.
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# Session factory used ONLY by the background extraction task, never
# by the request path. Deliberately a separate module-level name (not
# reused from get_db) so tests can swap it independently: a background
# task scheduled via BackgroundTasks.add_task() is a plain function
# call, not something FastAPI resolves through Depends(...), so
# app.dependency_overrides has no effect on it. tests/conftest.py
# monkeypatches this exact attribute to point at TestSessionLocal for
# the duration of the test session, and restores it afterward.
BACKGROUND_SESSION_FACTORY = SessionLocal


def _run_extraction_in_background(document_id: int) -> None:
    """
    Runs on FastAPI's background-task thread pool, strictly after the
    response has been sent. Creates and owns its own database session
    -- never the request-scoped session, which may already be closed
    or in use elsewhere by the time this runs, and which is not safe
    to share across threads regardless. process_document() itself is
    unchanged and has no idea whether its `db` came from a request or
    from here.
    """
    db = BACKGROUND_SESSION_FACTORY()
    try:
        process_document(document_id, db)
    finally:
        db.close()


def _cleanup_file(path: Path) -> None:
    try:
        if path.exists():
            path.unlink()
    except OSError:
        logger.exception("Failed to clean up orphaned file at %s", path)


@router.post(
    "/{case_id}/documents",
    response_model=DocumentUploadResponse,
    status_code=201,
)
async def upload_document(
    case_id: int,
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    # The uploaded file must be closed on every exit path -- success,
    # an early validation rejection, or an error partway through
    # writing/persisting -- so the whole endpoint body is wrapped in a
    # single try/finally rather than closing it in several places.
    try:
        # 1. Case must exist, belong to the current user, and not be
        # soft-deleted. A 404 is returned both when the case does not
        # exist and when it belongs to someone else, so this endpoint
        # can't be used to probe which case IDs exist for other users.
        case = (
            db.query(Case)
            .filter(
                Case.id == case_id,
                Case.user_id == current_user.id,
                Case.is_deleted == False,  # noqa: E712
            )
            .first()
        )
        if case is None:
            raise HTTPException(status_code=404, detail="Case not found")

        # 2. Validate extension first -- cheap, no I/O yet.
        original_filename = sanitize_original_filename(file.filename)
        if not original_filename:
            raise HTTPException(status_code=400, detail="Filename is required")

        normalized_type = get_normalized_type_from_extension(original_filename)
        if normalized_type is None:
            raise HTTPException(
                status_code=400,
                detail="Unsupported file type. Only PDF and DOCX files are accepted.",
            )

        # 3. Declared content-type is a secondary, non-authoritative
        # signal only. It is never the security mechanism -- actual file
        # content (magic bytes / DOCX structural check below) is. A
        # missing content-type, "application/octet-stream", or any value
        # we don't specifically recognize is accepted without question.
        # The only thing rejected here is an unambiguous cross-mismatch:
        # the client explicitly declared the *other* supported type's
        # exact MIME type (e.g. the DOCX MIME type on a file with a .pdf
        # extension).
        declared_type = (
            ALLOWED_CONTENT_TYPES.get(file.content_type) if file.content_type else None
        )
        if declared_type is not None and declared_type != normalized_type:
            raise HTTPException(
                status_code=400,
                detail="Declared content type does not match the file extension.",
            )

        # 4. Prepare destination. case_id is an integer path parameter
        # validated by FastAPI, and the stored filename is generated by
        # us (uuid-based) -- no user-controlled input reaches the
        # filesystem path, which rules out path traversal via the
        # upload itself.
        dest_dir = get_case_upload_dir(case_id)
        stored_filename = generate_stored_filename(normalized_type)
        dest_path = dest_dir / stored_filename

        # 5. Stream the upload to disk in fixed-size chunks, enforcing
        # the size limit as we go (never trusting a client-supplied
        # Content-Length header), and checking magic bytes against the
        # first chunk before writing anything further. For DOCX this
        # first-chunk check only confirms "looks like a ZIP" -- the
        # real structural check runs after the full file is written
        # (step 6).
        total_bytes = 0
        magic_checked = False

        try:
            with open(dest_path, "wb") as out_file:
                while True:
                    chunk = await file.read(UPLOAD_CHUNK_SIZE)
                    if not chunk:
                        break

                    if not magic_checked:
                        if not validate_magic_bytes(chunk, normalized_type):
                            raise HTTPException(
                                status_code=400,
                                detail="File content does not match its file extension.",
                            )
                        magic_checked = True

                    total_bytes += len(chunk)
                    if total_bytes > MAX_UPLOAD_SIZE_BYTES:
                        raise HTTPException(
                            status_code=413,
                            detail="File exceeds the maximum allowed size.",
                        )

                    out_file.write(chunk)
        except HTTPException:
            _cleanup_file(dest_path)
            raise
        except Exception:
            logger.exception("Unexpected error while saving uploaded file")
            _cleanup_file(dest_path)
            raise HTTPException(status_code=500, detail="Failed to save uploaded file")

        if total_bytes == 0:
            _cleanup_file(dest_path)
            raise HTTPException(status_code=400, detail="Uploaded file is empty")

        # 6. DOCX structural validation. The magic-byte check above only
        # proved this is *a* ZIP file; this confirms it is actually a
        # well-formed OOXML .docx by checking for the entries every
        # .docx must contain. Uses only the standard-library zipfile
        # module. PDF validation is intentionally left at the
        # magic-byte check alone, unchanged.
        if normalized_type == "docx" and not is_valid_docx_structure(dest_path):
            _cleanup_file(dest_path)
            raise HTTPException(
                status_code=400,
                detail="File is not a valid DOCX document.",
            )

        # 7. Persist the Document and its DocumentProcessingJob
        # together. If the database commit fails, the saved file is
        # removed so it doesn't become an orphan with no corresponding
        # record.
        relative_path = str(dest_path.relative_to(BACKEND_ROOT))

        try:
            new_document = Document(
                case_id=case.id,
                filename=original_filename,
                file_path=relative_path,
                file_type=normalized_type,
                processing_status="pending",
                is_deleted=False,
            )
            db.add(new_document)
            db.flush()  # assigns new_document.id without committing yet

            new_job = DocumentProcessingJob(
                document_id=new_document.id,
                job_type="text_extraction",
                status="queued",
            )
            db.add(new_job)

            db.commit()
            db.refresh(new_document)
            db.refresh(new_job)
        except Exception:
            db.rollback()
            logger.exception("Failed to create document/processing job records")
            _cleanup_file(dest_path)
            raise HTTPException(status_code=500, detail="Failed to save document record")

        # 8. Schedule automatic text extraction to run after the
        # response is sent. Only the document ID crosses into the
        # background task -- never this request's `db` session, which
        # is not safe to use from another thread and may be closed by
        # the time the background task runs.
        background_tasks.add_task(_run_extraction_in_background, new_document.id)

        return DocumentUploadResponse(
            id=new_document.id,
            case_id=new_document.case_id,
            filename=new_document.filename,
            file_type=new_document.file_type,
            processing_status=new_document.processing_status,
            page_count=new_document.page_count,
            uploaded_at=new_document.uploaded_at,
            processing_job_id=new_job.id,
            processing_job_status=new_job.status,
        )
    finally:
        await file.close()


@router.get(
    "/{case_id}/documents",
    response_model=list[DocumentUploadResponse],
)
def get_case_documents(
    case_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Return all active documents belonging to the authenticated user's case.

    The case ownership check intentionally returns the same 404 response
    for a missing case and a case owned by another user, preventing case-ID
    enumeration across users.
    """
    # 1. Verify that the case exists, belongs to the current user, and
    # is not soft-deleted.
    case = (
        db.query(Case)
        .filter(
            Case.id == case_id,
            Case.user_id == current_user.id,
            Case.is_deleted == False,  # noqa: E712
        )
        .first()
    )

    if case is None:
        raise HTTPException(status_code=404, detail="Case not found")

    # 2. Fetch only active documents for this case.
    documents = (
        db.query(Document)
        .filter(
            Document.case_id == case_id,
            Document.is_deleted == False,  # noqa: E712
        )
        .order_by(Document.uploaded_at.desc(), Document.id.desc())
        .all()
    )

    # 3. Build the same response shape used by the upload endpoint,
    # including the latest processing job for each document.
    responses = []

    for document in documents:
        job = (
            db.query(DocumentProcessingJob)
            .filter(DocumentProcessingJob.document_id == document.id)
            .order_by(DocumentProcessingJob.id.desc())
            .first()
        )

        responses.append(
            DocumentUploadResponse(
                id=document.id,
                case_id=document.case_id,
                filename=document.filename,
                file_type=document.file_type,
                processing_status=document.processing_status,
                page_count=document.page_count,
                uploaded_at=document.uploaded_at,
                processing_job_id=job.id if job else None,
                processing_job_status=job.status if job else None,
            )
        )

    return responses


@router.delete(
    "/{case_id}/documents/{document_id}",
)
def delete_document(
    case_id: int,
    document_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Soft-delete a document and remove its physical file.

    The document must belong to the authenticated user's case.
    """

    # 1. Verify that the case belongs to the logged-in user.
    case = (
        db.query(Case)
        .filter(
            Case.id == case_id,
            Case.user_id == current_user.id,
            Case.is_deleted == False,  # noqa: E712
        )
        .first()
    )

    if case is None:
        raise HTTPException(status_code=404, detail="Case not found")

    # 2. Find the active document belonging to this case.
    document = (
        db.query(Document)
        .filter(
            Document.id == document_id,
            Document.case_id == case_id,
            Document.is_deleted == False,  # noqa: E712
        )
        .first()
    )

    if document is None:
        raise HTTPException(status_code=404, detail="Document not found")

    # 3. Delete the physical file if it exists.
    file_path = BACKEND_ROOT / document.file_path

    try:
        if file_path.exists():
            file_path.unlink()
    except OSError:
        logger.exception(
            "Failed to delete document file at %s",
            file_path,
        )
        raise HTTPException(
            status_code=500,
            detail="Failed to delete document file",
        )

    # 4. Soft-delete the database record.
    document.is_deleted = True

    # Mark the document as deleted so it cannot be processed again.
    document.processing_status = "deleted"

    try:
        db.commit()
    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Failed to delete document",
        )

    return {
        "message": "Document deleted successfully",
        "document_id": document.id,
        "filename": document.filename,
    }