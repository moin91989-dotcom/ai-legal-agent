"""
Tests for services/document_extraction.py and
services/document_processing.py.

These tests reuse the existing isolated PostgreSQL test database and
dependency-override setup from tests/conftest.py -- no new database
connection is created here. They never touch the development
database.

Test PDF/DOCX fixtures are built entirely in memory (fpdf2 for a PDF
with real extractable text, pypdf for a blank/no-text PDF, python-docx
for a DOCX) and written to real temporary files on disk, since
extraction reads from a file path. Temp files are cleaned up in a
`finally` block in every test; none of them live under
backend/uploads/, so they are unrelated to the upload-file cleanup
logic in conftest.py.

Note: Document.file_path is stored here as an absolute temp-file path
rather than a path relative to BACKEND_ROOT (as production uploads
store it). This works correctly with process_document() because of a
standard pathlib behavior: joining BACKEND_ROOT with an already
absolute path simply yields that absolute path back
(`BACKEND_ROOT / "/abs/path"` == `Path("/abs/path")`), so no change to
production code or path handling is needed to support it.
"""

import io
import os
import tempfile
import uuid
from pathlib import Path

import pytest
from docx import Document as DocxDocument
from fpdf import FPDF
from pypdf import PdfWriter

from tests.conftest import TestSessionLocal
from models.user import User
from models.case import Case
from models.document import Document
from models.document_processing_job import DocumentProcessingJob
from services.document_extraction import (
    PDF_PAGE_SEPARATOR,
    extract_text_and_page_count,
)
from services.document_processing import DocumentNotFoundError, process_document


# ---------------------------------------------------------------------------
# Fixture builders
# ---------------------------------------------------------------------------

def _build_pdf_with_text_bytes(num_pages: int) -> bytes:
    pdf = FPDF()
    for page_num in range(1, num_pages + 1):
        pdf.add_page()
        pdf.set_font("Helvetica", size=12)
        pdf.cell(0, 10, f"Sample legal text on page {page_num}.")
    return bytes(pdf.output())


def _build_blank_pdf_bytes(num_pages: int) -> bytes:
    writer = PdfWriter()
    for _ in range(num_pages):
        writer.add_blank_page(width=200, height=200)
    buffer = io.BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


def _build_docx_bytes(paragraphs) -> bytes:
    doc = DocxDocument()
    for paragraph in paragraphs:
        doc.add_paragraph(paragraph)
    buffer = io.BytesIO()
    doc.save(buffer)
    return buffer.getvalue()


def _write_temp_file(content_bytes: bytes, suffix: str) -> Path:
    fd, path_str = tempfile.mkstemp(suffix=suffix)
    with os.fdopen(fd, "wb") as f:
        f.write(content_bytes)
    return Path(path_str)


def _unique_email() -> str:
    return f"extract_test_{uuid.uuid4().hex[:10]}@example.com"


def _create_user_and_case(db) -> int:
    user = User(
        name="Extraction Test User",
        email=_unique_email(),
        # Placeholder only -- these tests never authenticate, so this
        # does not need to be a real Argon2 hash, just a non-null value
        # satisfying the column constraint.
        password_hash="not-a-real-hash-test-only",
    )
    db.add(user)
    db.flush()

    case = Case(user_id=user.id, case_name="Extraction Test Case")
    db.add(case)
    db.commit()
    db.refresh(case)
    return case.id


def _create_document(
    db, case_id: int, file_path: Path, file_type: str, is_deleted: bool = False
) -> Document:
    document = Document(
        case_id=case_id,
        filename=f"test.{file_type}",
        file_path=str(file_path),
        file_type=file_type,
        processing_status="pending",
        is_deleted=is_deleted,
    )
    db.add(document)
    db.commit()
    db.refresh(document)
    return document


# ---------------------------------------------------------------------------
# Extraction service tests (pure, no database)
# ---------------------------------------------------------------------------

def test_extract_pdf_returns_text_and_page_count():
    path = _write_temp_file(_build_pdf_with_text_bytes(num_pages=3), ".pdf")
    try:
        result = extract_text_and_page_count(path, "pdf")
        assert result.page_count == 3
        assert "page 1" in result.extracted_text.lower()
        assert "page 3" in result.extracted_text.lower()
    finally:
        os.remove(path)


def test_extract_pdf_handles_no_extractable_text_gracefully():
    num_pages = 2
    path = _write_temp_file(_build_blank_pdf_bytes(num_pages=num_pages), ".pdf")
    try:
        result = extract_text_and_page_count(path, "pdf")
        assert result.page_count == num_pages

        expected_text = "".join(
            PDF_PAGE_SEPARATOR.format(page_number=i) for i in range(1, num_pages + 1)
        ).strip()
        assert result.extracted_text == expected_text
    finally:
        os.remove(path)


def test_extract_docx_returns_text_and_none_page_count():
    path = _write_temp_file(
        _build_docx_bytes(["First paragraph.", "Second paragraph."]), ".docx"
    )
    try:
        result = extract_text_and_page_count(path, "docx")
        assert result.page_count is None
        assert "First paragraph." in result.extracted_text
        assert "Second paragraph." in result.extracted_text
    finally:
        os.remove(path)


# ---------------------------------------------------------------------------
# process_document() tests (database-backed, using the isolated test DB)
# ---------------------------------------------------------------------------

def test_process_document_pdf_success_updates_document_and_job():
    db = TestSessionLocal()
    try:
        case_id = _create_user_and_case(db)
        path = _write_temp_file(_build_pdf_with_text_bytes(num_pages=2), ".pdf")
        try:
            document = _create_document(db, case_id, path, "pdf")

            result_document = process_document(document.id, db)

            assert result_document.processing_status == "completed"
            assert result_document.page_count == 2
            assert "page 1" in result_document.extracted_text.lower()

            job = (
                db.query(DocumentProcessingJob)
                .filter(DocumentProcessingJob.document_id == document.id)
                .first()
            )
            assert job is not None
            assert job.status == "completed"
            assert job.started_at is not None
            assert job.finished_at is not None
            assert job.error_message is None
        finally:
            os.remove(path)
    finally:
        db.close()


def test_process_document_docx_success_page_count_is_none():
    db = TestSessionLocal()
    try:
        case_id = _create_user_and_case(db)
        path = _write_temp_file(_build_docx_bytes(["Only paragraph."]), ".docx")
        try:
            document = _create_document(db, case_id, path, "docx")

            result_document = process_document(document.id, db)

            assert result_document.processing_status == "completed"
            assert result_document.page_count is None
            assert "Only paragraph." in result_document.extracted_text

            job = (
                db.query(DocumentProcessingJob)
                .filter(DocumentProcessingJob.document_id == document.id)
                .first()
            )
            assert job is not None
            assert job.status == "completed"
        finally:
            os.remove(path)
    finally:
        db.close()


def test_process_document_missing_file_marks_failed():
    db = TestSessionLocal()
    try:
        case_id = _create_user_and_case(db)
        nonexistent_path = (
            Path(tempfile.gettempdir()) / f"does-not-exist-{uuid.uuid4().hex}.pdf"
        )
        document = _create_document(db, case_id, nonexistent_path, "pdf")

        result_document = process_document(document.id, db)

        assert result_document.processing_status == "failed"

        job = (
            db.query(DocumentProcessingJob)
            .filter(DocumentProcessingJob.document_id == document.id)
            .first()
        )
        assert job is not None
        assert job.status == "failed"
        assert job.error_message is not None
        assert job.error_message.startswith("Processing failed:")
    finally:
        db.close()


def test_process_document_corrupt_pdf_marks_failed_with_safe_error_message():
    db = TestSessionLocal()
    try:
        case_id = _create_user_and_case(db)
        garbage_bytes = b"this is not a real pdf file, just garbage bytes"
        path = _write_temp_file(garbage_bytes, ".pdf")
        try:
            document = _create_document(db, case_id, path, "pdf")

            result_document = process_document(document.id, db)

            assert result_document.processing_status == "failed"

            job = (
                db.query(DocumentProcessingJob)
                .filter(DocumentProcessingJob.document_id == document.id)
                .first()
            )
            assert job is not None
            assert job.status == "failed"
            assert job.error_message is not None
            # Safe/generic: names only the exception type, never any
            # fragment of the document's actual (garbage) content.
            assert "garbage bytes" not in job.error_message
            assert job.error_message.startswith("Processing failed:")
        finally:
            os.remove(path)
    finally:
        db.close()


def test_process_document_nonexistent_id_raises_not_found():
    db = TestSessionLocal()
    try:
        with pytest.raises(DocumentNotFoundError):
            process_document(999999999, db)
    finally:
        db.close()


def test_process_document_soft_deleted_raises_not_found():
    db = TestSessionLocal()
    try:
        case_id = _create_user_and_case(db)
        path = _write_temp_file(_build_pdf_with_text_bytes(num_pages=1), ".pdf")
        try:
            document = _create_document(db, case_id, path, "pdf", is_deleted=True)

            with pytest.raises(DocumentNotFoundError):
                process_document(document.id, db)
        finally:
            os.remove(path)
    finally:
        db.close()