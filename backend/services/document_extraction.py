"""
Document text extraction service.

Given a local file path and a normalized file type ("pdf" or "docx"),
extracts text content and (when determinable) a page count. This
module has no knowledge of the database or of DocumentProcessingJob --
it is a pure extraction utility, reusable from the processing service
in document_processing.py, from tests, or from a future background
worker without dragging in any database dependency.

Extracted document content is never logged anywhere in this module --
only page counts, lengths, and exception types are ever logged.
"""

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from docx import Document as DocxDocument
from pypdf import PdfReader

logger = logging.getLogger(__name__)


class UnsupportedFileTypeError(Exception):
    """Raised when asked to extract a file_type this service doesn't support."""


class ExtractionError(Exception):
    """Raised when extraction fails for an otherwise-supported file type."""


@dataclass
class ExtractionResult:
    extracted_text: str
    page_count: Optional[int]


# Inserted between pages so page boundaries stay identifiable in the
# stored text for later page-level legal research use, without needing
# a separate per-page table in Phase 1.
PDF_PAGE_SEPARATOR = "\n\n--- page {page_number} ---\n\n"

DOCX_PARAGRAPH_SEPARATOR = "\n"


def extract_pdf(file_path: Path) -> ExtractionResult:
    """
    Extracts text from every page of a PDF, in page order, along with
    the total page count. A single unreadable page is skipped (logged,
    not raised) rather than failing the whole document -- but a PDF
    that cannot be opened at all raises ExtractionError.
    """
    try:
        reader = PdfReader(str(file_path))
    except Exception as exc:
        # pypdf can raise several different exception types for a
        # corrupt/unreadable file depending on version and failure
        # mode; caught broadly here and normalized to ExtractionError
        # so callers only need to handle one exception type.
        raise ExtractionError(f"Could not open PDF file: {type(exc).__name__}") from exc

    page_count = len(reader.pages)
    text_parts = []

    for index, page in enumerate(reader.pages, start=1):
        try:
            page_text = page.extract_text() or ""
        except Exception as exc:
            # A single malformed page shouldn't fail the whole
            # document -- log and continue with empty text for that
            # page.
            logger.warning(
                "Failed to extract text from PDF page %s (error type: %s)",
                index,
                type(exc).__name__,
            )
            page_text = ""

        text_parts.append(PDF_PAGE_SEPARATOR.format(page_number=index) + page_text.strip())

    extracted_text = "".join(text_parts).strip()
    return ExtractionResult(extracted_text=extracted_text, page_count=page_count)


def extract_docx(file_path: Path) -> ExtractionResult:
    """
    Extracts paragraph text from a DOCX, in document order, joined
    with a simple newline separator. page_count is always None: DOCX
    files do not store a reliable page count -- actual pagination
    depends on rendering (fonts, margins, the application that
    eventually views/prints it), not anything the file itself records.
    """
    try:
        doc = DocxDocument(str(file_path))
    except Exception as exc:
        raise ExtractionError(f"Could not open DOCX file: {type(exc).__name__}") from exc

    paragraphs = [paragraph.text for paragraph in doc.paragraphs]
    extracted_text = DOCX_PARAGRAPH_SEPARATOR.join(paragraphs).strip()

    return ExtractionResult(extracted_text=extracted_text, page_count=None)


def extract_text_and_page_count(file_path: Path, file_type: str) -> ExtractionResult:
    """
    Single entry point used by the processing service. Dispatches to
    the correct extractor based on the document's normalized file_type
    ("pdf" or "docx", matching documents.file_type as already stored
    by the upload endpoint).
    """
    normalized = (file_type or "").lower()

    if normalized == "pdf":
        return extract_pdf(file_path)
    if normalized == "docx":
        return extract_docx(file_path)

    raise UnsupportedFileTypeError(f"Unsupported file type for extraction: {file_type}")