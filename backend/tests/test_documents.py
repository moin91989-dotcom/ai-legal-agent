"""
Tests for POST /cases/{case_id}/documents.

These tests run against a separate, disposable PostgreSQL test
database (ai_legal_agent_test), managed by tests/conftest.py. They
never connect to the development database and never reference
existing development data such as case_id=1.
"""

import io
import uuid
import zipfile

from fastapi.testclient import TestClient
from fpdf import FPDF

from main import app
import api.cases as cases_api
from tests.conftest import TestSessionLocal
from models.user import User
from models.case import Case
from models.document import Document
from models.document_processing_job import DocumentProcessingJob
from models.ai_analysis_run import AIAnalysisRun
from models.legal_issue import LegalIssue

client = TestClient(app)

PDF_MIME = "application/pdf"
DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"

def _build_valid_pdf_bytes() -> bytes:
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Arial", size=12)
    pdf.cell(200, 10, text="PDF upload test document")
    return bytes(pdf.output())


PDF_BYTES = _build_valid_pdf_bytes()
TXT_BYTES = b"this is a plain text file, not a pdf or docx"


def _build_minimal_docx_bytes() -> bytes:
    """A structurally valid (if otherwise empty) OOXML .docx: a ZIP
    archive containing the two entries every real .docx must have."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as zf:
        zf.writestr("[Content_Types].xml", "<Types/>")
        zf.writestr("word/document.xml", "<w:document/>")
    return buffer.getvalue()


def _build_zip_without_docx_structure_bytes() -> bytes:
    """A valid ZIP file that is NOT a valid DOCX -- missing the
    required OOXML entries. Used to confirm the structural check
    catches this, not just the ZIP-magic-byte check."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as zf:
        zf.writestr("not_a_docx_entry.txt", "hello")
    return buffer.getvalue()


DOCX_BYTES = _build_minimal_docx_bytes()
FAKE_ZIP_BYTES = _build_zip_without_docx_structure_bytes()


def _unique_email() -> str:
    return f"test_{uuid.uuid4().hex[:10]}@example.com"


def _register_and_login():
    email = _unique_email()
    password = "TestPassword123!"

    register_resp = client.post(
        "/auth/register",
        json={"name": "Test User", "email": email, "password": password},
    )
    assert register_resp.status_code == 200, register_resp.text
    user_id = register_resp.json()["user_id"]

    login_resp = client.post(
        "/auth/login",
        data={"username": email, "password": password},
    )
    assert login_resp.status_code == 200, login_resp.text
    token = login_resp.json()["access_token"]

    return user_id, token


def _create_case(token: str) -> int:
    resp = client.post(
        "/cases/",
        params={"case_name": "Upload Test Case"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200, resp.text
    return resp.json()["case_id"]


def test_upload_pdf_as_owner_succeeds():
    _, token = _register_and_login()
    case_id = _create_case(token)

    resp = client.post(
        f"/cases/{case_id}/documents",
        headers={"Authorization": f"Bearer {token}"},
        files={"file": ("evidence.pdf", io.BytesIO(PDF_BYTES), PDF_MIME)},
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["filename"] == "evidence.pdf"
    assert body["file_type"] == "pdf"
    assert body["processing_status"] == "pending"
    assert body["processing_job_status"] == "queued"

    db = TestSessionLocal()
    try:
        doc = db.query(Document).filter(Document.id == body["id"]).first()
        job = (
            db.query(DocumentProcessingJob)
            .filter(DocumentProcessingJob.document_id == body["id"])
            .first()
        )
        assert doc is not None
        assert doc.is_deleted is False
        assert job is not None
        assert job.job_type == "text_extraction"
        assert job.status == "completed"
    finally:
        db.close()


def test_upload_docx_as_owner_succeeds():
    _, token = _register_and_login()
    case_id = _create_case(token)

    resp = client.post(
        f"/cases/{case_id}/documents",
        headers={"Authorization": f"Bearer {token}"},
        files={"file": ("contract.docx", io.BytesIO(DOCX_BYTES), DOCX_MIME)},
    )
    assert resp.status_code == 201, resp.text
    assert resp.json()["file_type"] == "docx"


def test_upload_without_auth_is_rejected():
    _, token = _register_and_login()
    case_id = _create_case(token)

    resp = client.post(
        f"/cases/{case_id}/documents",
        files={"file": ("evidence.pdf", io.BytesIO(PDF_BYTES), PDF_MIME)},
    )
    assert resp.status_code == 401


def test_upload_to_another_users_case_is_rejected():
    _, owner_token = _register_and_login()
    case_id = _create_case(owner_token)
    _, other_token = _register_and_login()

    resp = client.post(
        f"/cases/{case_id}/documents",
        headers={"Authorization": f"Bearer {other_token}"},
        files={"file": ("evidence.pdf", io.BytesIO(PDF_BYTES), PDF_MIME)},
    )
    assert resp.status_code == 404


def test_unsupported_file_type_is_rejected():
    _, token = _register_and_login()
    case_id = _create_case(token)

    resp = client.post(
        f"/cases/{case_id}/documents",
        headers={"Authorization": f"Bearer {token}"},
        files={"file": ("notes.txt", io.BytesIO(TXT_BYTES), "text/plain")},
    )
    assert resp.status_code == 400


def test_mismatched_magic_bytes_is_rejected():
    """A .pdf extension whose content is not actually a PDF must be
    rejected by the magic-byte check, not just the extension check."""
    _, token = _register_and_login()
    case_id = _create_case(token)

    resp = client.post(
        f"/cases/{case_id}/documents",
        headers={"Authorization": f"Bearer {token}"},
        files={"file": ("fake.pdf", io.BytesIO(TXT_BYTES), PDF_MIME)},
    )
    assert resp.status_code == 400


def test_zip_without_docx_structure_is_rejected():
    """A .docx extension whose content is a real ZIP file (so it passes
    the magic-byte check) but lacks the required OOXML entries must be
    rejected by the DOCX structural check."""
    _, token = _register_and_login()
    case_id = _create_case(token)

    resp = client.post(
        f"/cases/{case_id}/documents",
        headers={"Authorization": f"Bearer {token}"},
        files={"file": ("fake.docx", io.BytesIO(FAKE_ZIP_BYTES), DOCX_MIME)},
    )
    assert resp.status_code == 400


def test_generic_content_type_is_accepted_for_valid_pdf():
    """A valid PDF sent with a generic/missing content-type (as many
    browsers or tools do) must NOT be rejected just for that reason."""
    _, token = _register_and_login()
    case_id = _create_case(token)

    resp = client.post(
        f"/cases/{case_id}/documents",
        headers={"Authorization": f"Bearer {token}"},
        files={
            "file": ("evidence.pdf", io.BytesIO(PDF_BYTES), "application/octet-stream")
        },
    )
    assert resp.status_code == 201, resp.text


def test_cross_type_content_type_mismatch_is_rejected():
    """A .pdf-named file explicitly declared with the DOCX MIME type is
    an unambiguous cross-mismatch and should be rejected, even before
    the content is inspected."""
    _, token = _register_and_login()
    case_id = _create_case(token)

    resp = client.post(
        f"/cases/{case_id}/documents",
        headers={"Authorization": f"Bearer {token}"},
        files={"file": ("evidence.pdf", io.BytesIO(PDF_BYTES), DOCX_MIME)},
    )
    assert resp.status_code == 400


def _build_pdf_with_known_text_bytes(text: str) -> bytes:
    """
    Builds a real, minimal PDF with actual extractable text.

    This is deliberately separate from the PDF_BYTES fixture used
    above: PDF_BYTES is only magic-byte-valid header bytes with no
    real page/content structure (sufficient for the upload-validation
    tests, which only need to pass the magic-byte check), but it is
    not a well-formed PDF and would fail real text extraction if
    processed. This helper is used only by the automatic-extraction
    integration test below, which needs the actual extraction to
    succeed and produce known text.
    """
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=12)
    pdf.cell(0, 10, text)
    return bytes(pdf.output())


def test_upload_triggers_automatic_extraction_to_completed():
    """
    Exercises the real POST /cases/{case_id}/documents endpoint end to
    end -- this test never calls process_document() or
    _run_extraction_in_background() directly. It proves that a
    successful upload through the actual endpoint automatically
    schedules and runs extraction via FastAPI's BackgroundTasks.

    Starlette's TestClient runs BackgroundTasks synchronously as part
    of the request/response cycle, so the database can be asserted
    against immediately after client.post() returns -- no sleep or
    polling is used or needed.

    Reads back through the isolated TestSessionLocal (never production
    SessionLocal), consistent with every other test in this file.
    Cleanup of the created rows/files is handled by the existing
    session-scoped fixture in conftest.py, the same as every other
    test here -- no per-test cleanup is added.
    """
    _, token = _register_and_login()
    case_id = _create_case(token)

    known_text = "Automatic extraction integration test content."
    pdf_bytes = _build_pdf_with_known_text_bytes(known_text)

    resp = client.post(
        f"/cases/{case_id}/documents",
        headers={"Authorization": f"Bearer {token}"},
        files={"file": ("auto_extract.pdf", io.BytesIO(pdf_bytes), PDF_MIME)},
    )
    assert resp.status_code == 201, resp.text
    document_id = resp.json()["id"]

    db = TestSessionLocal()
    try:
        document = db.query(Document).filter(Document.id == document_id).first()
        job = (
            db.query(DocumentProcessingJob)
            .filter(DocumentProcessingJob.document_id == document_id)
            .first()
        )

        assert document is not None
        assert document.processing_status == "completed"
        assert document.page_count == 1
        assert known_text in document.extracted_text

        assert job is not None
        assert job.status == "completed"
        assert job.started_at is not None
        assert job.finished_at is not None
        assert job.error_message is None
    finally:
        db.close()

def test_case_analysis_saves_ai_identified_legal_issues(monkeypatch):
    _, token = _register_and_login()
    case_id = _create_case(token)

    known_text = "The defendant failed to perform contractual obligations."
    pdf_bytes = _build_pdf_with_known_text_bytes(known_text)

    upload = client.post(
        f"/cases/{case_id}/documents",
        headers={"Authorization": f"Bearer {token}"},
        files={"file": ("legal_issue_test.pdf", io.BytesIO(pdf_bytes), PDF_MIME)},
    )
    assert upload.status_code == 201, upload.text
    assert upload.json()["processing_status"] == "pending" or upload.json()["processing_status"] == "completed"

    monkeypatch.setattr(
        cases_api,
        "analyze_documents_with_cache",
        lambda documents, db, analysis_run_id: {
            "summary": "A contractual dispute involving non-performance.",
            "parties": [],
            "facts": [],
            "events": [],
            "claims": [],
        },
    )

    monkeypatch.setattr(
        cases_api,
        "identify_legal_issues",
        lambda text: [{
            "title": "Breach of contract",
            "issue_question": "Whether the defendant breached the contract?",
            "description": "The supplied facts indicate non-performance.",
            "category": "Contract",
            "priority": 2,
            "confidence": 0.9,
        }],
    )

    response = client.post(
        f"/cases/{case_id}/analyze",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert len(body["legal_issues"]) == 1
    assert body["legal_issues"][0]["title"] == "Breach of contract"

    db = TestSessionLocal()
    try:
        analysis_run = (
            db.query(AIAnalysisRun)
            .filter(AIAnalysisRun.id == body["analysis_run_id"])
            .first()
        )
        saved_issue = (
            db.query(LegalIssue)
            .filter(
                LegalIssue.case_id == case_id,
                LegalIssue.ai_analysis_run_id == body["analysis_run_id"],
            )
            .first()
        )

        assert analysis_run is not None
        assert analysis_run.status == "completed"
        assert saved_issue is not None
        assert saved_issue.title == "Breach of contract"
        assert saved_issue.issue_question == (
            "Whether the defendant breached the contract?"
        )
        assert saved_issue.priority == 2
        assert saved_issue.confidence == 0.9
        assert saved_issue.status == "proposed"
    finally:
        db.close()


from models.ai_analysis_chunk import AIAnalysisChunk
from services import persistent_case_analysis


def test_persistent_case_analysis_reuses_completed_chunks(monkeypatch):
    _, token = _register_and_login()
    case_id = _create_case(token)

    db = TestSessionLocal()
    try:
        document = Document(
            case_id=case_id,
            filename="cache_test.pdf",
            file_path="uploads/cache_test.pdf",
            file_type="pdf",
            extracted_text="A fictional tax dispute involving a disputed assessment.",
            processing_status="completed",
            page_count=1,
        )
        db.add(document)

        first_run = AIAnalysisRun(
            case_id=case_id,
            run_type="case_understanding",
            model_name="openai/gpt-oss-20b",
            status="running",
        )
        db.add(first_run)
        db.commit()
        db.refresh(document)
        db.refresh(first_run)

        calls = []

        def fake_call_groq(prompt):
            calls.append(prompt)
            return (
                '{"summary":"A fictional tax dispute.",'
                '"parties":[],"facts":[],"events":[],"claims":[]}'
            )

        monkeypatch.setattr(
            persistent_case_analysis.case_analysis,
            "_call_groq",
            fake_call_groq,
        )

        first_result = persistent_case_analysis.analyze_documents_with_cache(
            [document], db, first_run.id
        )

        second_run = AIAnalysisRun(
            case_id=case_id,
            run_type="case_understanding",
            model_name="openai/gpt-oss-20b",
            status="running",
        )
        db.add(second_run)
        db.commit()
        db.refresh(second_run)

        second_result = persistent_case_analysis.analyze_documents_with_cache(
            [document], db, second_run.id
        )

        cached_chunks = (
            db.query(AIAnalysisChunk)
            .filter(AIAnalysisChunk.document_id == document.id)
            .all()
        )

        assert first_result == second_result
        assert len(calls) == 1
        assert len(cached_chunks) == 1
        assert cached_chunks[0].status == "completed"
        assert cached_chunks[0].analysis_run_id == second_run.id

    finally:
        db.close()


def test_persistent_case_analysis_retries_failed_chunks(monkeypatch):
    _, token = _register_and_login()
    case_id = _create_case(token)

    db = TestSessionLocal()
    try:
        document = Document(
            case_id=case_id,
            filename="retry_test.pdf",
            file_path="uploads/retry_test.pdf",
            file_type="pdf",
            extracted_text="A fictional dispute requiring legal analysis.",
            processing_status="completed",
            page_count=1,
        )
        db.add(document)

        analysis_run = AIAnalysisRun(
            case_id=case_id,
            run_type="case_understanding",
            model_name="openai/gpt-oss-20b",
            status="running",
        )
        db.add(analysis_run)
        db.commit()
        db.refresh(document)
        db.refresh(analysis_run)

        calls = []

        def fake_call_groq(prompt):
            calls.append(prompt)
            if len(calls) == 1:
                raise RuntimeError("Simulated temporary provider failure")

            return (
                '{"summary":"Recovered analysis.",'
                '"parties":[],"facts":[],"events":[],"claims":[]}'
            )

        monkeypatch.setattr(
            persistent_case_analysis.case_analysis,
            "_call_groq",
            fake_call_groq,
        )

        try:
            persistent_case_analysis.analyze_documents_with_cache(
                [document], db, analysis_run.id
            )
            assert False, "First attempt should fail"
        except RuntimeError as exc:
            assert "temporary provider failure" in str(exc)

        cached = (
            db.query(AIAnalysisChunk)
            .filter(AIAnalysisChunk.document_id == document.id)
            .one()
        )
        assert cached.status == "failed"

        result = persistent_case_analysis.analyze_documents_with_cache(
            [document], db, analysis_run.id
        )

        assert len(calls) == 2
        assert result["summary"] == "Recovered analysis."
        assert cached.status == "completed"
        assert cached.result_json is not None

    finally:
        db.close()
