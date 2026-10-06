import os
import uuid
import zipfile
from pathlib import Path
from typing import Optional

# Backend project root (one level above /utils)
BACKEND_ROOT = Path(__file__).resolve().parent.parent
UPLOAD_ROOT = BACKEND_ROOT / "uploads" / "cases"

# Chunk size used when streaming uploaded files to disk.
UPLOAD_CHUNK_SIZE = 1024 * 1024  # 1 MB

# Maximum accepted upload size.
#
# Chosen for local development: typical case-document PDFs/DOCX files
# (pleadings, orders, contracts) run from a few hundred KB up to a few MB
# even when they run to dozens of pages. 20 MB leaves comfortable headroom
# for a scanned, image-heavy PDF while still bounding how much disk/time a
# single request can consume. This is a starting point for the prototype,
# not a permanent ceiling -- revisit once real scanned exhibits are in use.
MAX_UPLOAD_SIZE_BYTES = 20 * 1024 * 1024  # 20 MB

# Extension -> normalized file_type stored in documents.file_type
ALLOWED_EXTENSIONS = {
    ".pdf": "pdf",
    ".docx": "docx",
}

# Declared content-type -> normalized file_type.
# This is used only to catch an unambiguous cross-mismatch (e.g. a file
# with a .pdf extension whose browser-declared content-type is the DOCX
# MIME type). A missing content-type, "application/octet-stream", or any
# other value not in this map is never rejected on this basis alone --
# extension plus actual file content/structure (magic bytes / DOCX
# structural check) are the real security mechanism, not this header.
ALLOWED_CONTENT_TYPES = {
    "application/pdf": "pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": "docx",
}

# Minimal magic-byte signature for a quick, cheap first check before
# writing anything to disk.
# PDF files always start with "%PDF-".
PDF_MAGIC = b"%PDF-"

# DOCX files are ZIP containers, which start with the ZIP local file
# header signature "PK\x03\x04". This alone only proves "this is *a*
# ZIP file", not "this is a DOCX" -- see is_valid_docx_structure() below
# for the actual structural check performed once the full file is on
# disk.
DOCX_ZIP_MAGIC = b"PK\x03\x04"

# Entries every valid OOXML .docx file must contain. Presence of both is
# a reliable, standard-library-only way to confirm a ZIP file is
# actually a Word document, not just some other ZIP archive renamed to
# .docx.
REQUIRED_DOCX_ZIP_ENTRIES = {"[Content_Types].xml", "word/document.xml"}


def get_normalized_type_from_extension(filename: str) -> Optional[str]:
    ext = Path(filename).suffix.lower()
    return ALLOWED_EXTENSIONS.get(ext)


def sanitize_original_filename(filename: Optional[str]) -> str:
    """
    Strip any path components from a user-supplied filename before storing
    it as metadata. The stored filename is never used to build a
    filesystem path (we always generate our own stored filename), but it
    is sanitized anyway since it may later be reflected back to users
    (e.g. in a download response header).
    """
    return os.path.basename(filename or "").strip()


def generate_stored_filename(normalized_type: str) -> str:
    return f"{uuid.uuid4().hex}.{normalized_type}"


def validate_magic_bytes(header_bytes: bytes, normalized_type: str) -> bool:
    """
    Cheap first-pass check on the first chunk read, before most of the
    file has even been written to disk. For DOCX this only confirms
    "looks like a ZIP" -- the real structural check is
    is_valid_docx_structure(), run once the full file is written.
    """
    if normalized_type == "pdf":
        return header_bytes.startswith(PDF_MAGIC)
    if normalized_type == "docx":
        return header_bytes.startswith(DOCX_ZIP_MAGIC)
    return False


def is_valid_docx_structure(path: Path) -> bool:
    """
    Confirms a file on disk is actually a well-formed OOXML .docx, not
    just an arbitrary ZIP archive renamed to .docx. Uses only the
    standard-library zipfile module -- no external/system dependency.

    Checks:
    - the file opens as a valid ZIP archive at all
    - none of its entries are corrupted (zf.testzip())
    - it contains the entries every .docx must have
    """
    try:
        with zipfile.ZipFile(path) as zf:
            if zf.testzip() is not None:
                return False
            names = set(zf.namelist())
            return REQUIRED_DOCX_ZIP_ENTRIES.issubset(names)
    except zipfile.BadZipFile:
        return False


def get_case_upload_dir(case_id: int) -> Path:
    """
    Returns backend/uploads/cases/{case_id}/, creating it if needed.
    case_id is always an integer path parameter validated by FastAPI
    before this is called, so it cannot introduce a path-traversal
    component here.
    """
    case_dir = UPLOAD_ROOT / str(case_id)
    case_dir.mkdir(parents=True, exist_ok=True)
    return case_dir