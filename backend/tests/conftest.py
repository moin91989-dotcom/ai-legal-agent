"""
Pytest configuration for backend tests.

This file creates and manages a completely separate PostgreSQL test
database, isolated from the development database configured in
backend/database.py. No test in this project connects to the
development database, drops/recreates development tables, or touches
existing development data (including case_id=1). This file never
imports database.py's `engine` or `SessionLocal`.

ONE-TIME SETUP REQUIRED before running these tests (only if the
database doesn't already exist):

    psql -U postgres -c "CREATE DATABASE ai_legal_agent_test;"

If your local Postgres user/password/host/port differ from the
placeholder below, either edit TEST_DATABASE_URL directly in this
file, or set the TEST_DATABASE_URL environment variable before running
pytest, e.g. (PowerShell):

    $env:TEST_DATABASE_URL = "postgresql://postgres:YOURPASSWORD@localhost:5432/ai_legal_agent_test"
    pytest tests/test_documents.py -v

Tables in this test database are created directly via
Base.metadata.create_all(), NOT via Alembic. That is intentional and
scoped only to this throwaway test database -- Alembic remains the
single source of truth for the real development database at all
times, and is never invoked from here.

UPLOAD FILE CLEANUP: document upload tests write real files into the
shared backend/uploads/cases/{case_id}/ directory (there is no
separate "test" upload root -- it's the same one the running
application uses). Because case IDs in the test database are its own
independent auto-incrementing sequence, a test case can end up with
the same case_id as a real development case (e.g. case_id=1, "Test
Criminal Case"), landing in the exact same directory. To stay safe
under that collision, cleanup is done by filesystem snapshot diff --
only files that did not exist before the test session and do exist
after it (i.e. were created by the tests, identifiable since the
production code always generates uuid-based filenames) are removed,
never anything by case_id alone. A directory is only removed if it
did not exist before the session AND is empty after test files are
removed -- a directory that already held real files is never touched,
even if a test also happened to write into it.

BACKGROUND-TASK SESSION ISOLATION: automatic text extraction is
triggered from api/documents.py via FastAPI's BackgroundTasks, which
calls a plain Python function (_run_extraction_in_background) rather
than something FastAPI resolves through Depends(...). Because of that,
app.dependency_overrides has no effect on it, no matter how the four
existing get_db overrides below are set up. That background function
instead reads a module-level attribute, api.documents.
BACKGROUND_SESSION_FACTORY, to obtain its own database session. This
fixture monkeypatches that exact attribute to TestSessionLocal for the
duration of the test session, and restores its original value
afterward, so that automatic extraction triggered during tests runs
against the isolated test database rather than the real development
database.
"""

import os
from pathlib import Path
from typing import Set

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from database import Base
from main import app
from utils.files import UPLOAD_ROOT

# Import every model so Base.metadata knows about all 10 application
# tables before create_all() runs against the test database.
from models.user import User  # noqa: F401
from models.case import Case  # noqa: F401
from models.document import Document  # noqa: F401
from models.document_processing_job import DocumentProcessingJob  # noqa: F401
from models.case_party import CaseParty  # noqa: F401
from models.case_fact import CaseFact  # noqa: F401
from models.case_event import CaseEvent  # noqa: F401
from models.case_claim import CaseClaim  # noqa: F401
from models.case_contradiction import CaseContradiction  # noqa: F401
from models.ai_analysis_run import AIAnalysisRun  # noqa: F401
from models.ai_analysis_chunk import AIAnalysisChunk  # noqa: F401
from models.case_summary import CaseSummary  # noqa: F401

from models.legal_issue import LegalIssue  # noqa: F401
from models.judgment import Judgment  # noqa: F401
from models.legal_authority import LegalAuthority  # noqa: F401
from models.judgment_analysis import JudgmentAnalysis  # noqa: F401
from models.precedent import Precedent  # noqa: F401
from models.research_run import ResearchRun  # noqa: F401
from models.research_source import ResearchSource  # noqa: F401
from models.research_query import ResearchQuery  # noqa: F401

import api.legal_research as legal_research_module
import api.precedents as precedents_module
import api.documents as documents_module
import services.legal_research.research_executor as research_executor_module
from api.auth import get_db as auth_get_db
from api.cases import get_db as cases_get_db
from api.documents import get_db as documents_get_db
from api.legal_research import get_db as legal_research_get_db
from api.precedents import get_db as precedents_get_db
from utils.auth import get_db as auth_util_get_db

TEST_DATABASE_URL = os.getenv("TEST_DATABASE_URL")

if not TEST_DATABASE_URL:
    raise RuntimeError(
        "TEST_DATABASE_URL is missing. "
        "Configure it in backend/.env before running tests."
    )

test_engine = create_engine(TEST_DATABASE_URL)
TestSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)


def _override_get_db():
    db = TestSessionLocal()
    try:
        yield db
    finally:
        db.close()


def _snapshot_upload_files() -> Set[Path]:
    if not UPLOAD_ROOT.exists():
        return set()
    return {p for p in UPLOAD_ROOT.rglob("*") if p.is_file()}


def _snapshot_upload_dirs() -> Set[Path]:
    if not UPLOAD_ROOT.exists():
        return set()
    return {p for p in UPLOAD_ROOT.rglob("*") if p.is_dir()}


def _remove_files(paths: Set[Path]) -> None:
    for path in paths:
        try:
            path.unlink()
        except OSError:
            # Already gone, or otherwise inaccessible -- best-effort
            # cleanup, never fatal to the test run.
            pass


def _remove_empty_new_dirs(new_dirs: Set[Path]) -> None:
    # Deepest directories first, so a parent that becomes empty only
    # after its child is removed still gets cleaned up in the same pass.
    for directory in sorted(new_dirs, key=lambda p: len(p.parts), reverse=True):
        try:
            if directory.exists() and directory.is_dir() and not any(directory.iterdir()):
                directory.rmdir()
        except OSError:
            pass


@pytest.fixture(scope="session", autouse=True)
def _setup_test_database():
    """
    Creates all tables in the separate test database before the test
    session starts, routes every request made through the TestClient
    to that test database for the duration of the session, routes the
    automatic-extraction background task to that same test database,
    drops the tables again afterward, and removes only the specific
    upload files (and any directories newly created for them) that the
    test session itself wrote to disk.

    Only ever touches `test_engine` (ai_legal_agent_test) for the
    database -- never the development engine from backend/database.py
    -- and only ever removes files it can positively identify as
    having appeared during this session.
    """
    Base.metadata.create_all(bind=test_engine)

    app.dependency_overrides[auth_get_db] = _override_get_db
    app.dependency_overrides[cases_get_db] = _override_get_db
    app.dependency_overrides[documents_get_db] = _override_get_db
    app.dependency_overrides[legal_research_get_db] = _override_get_db
    app.dependency_overrides[precedents_get_db] = _override_get_db
    app.dependency_overrides[auth_util_get_db] = _override_get_db

    # Background tasks scheduled via BackgroundTasks.add_task() are
    # plain function calls, not resolved through Depends(...), so the
    # dependency_overrides above have no effect on them. This separate
    # monkeypatch routes the automatic-extraction background task to
    # the same isolated test database instead.
    original_background_session_factory = documents_module.BACKGROUND_SESSION_FACTORY
    documents_module.BACKGROUND_SESSION_FACTORY = TestSessionLocal

    original_research_session_factory = research_executor_module.BACKGROUND_SESSION_FACTORY
    research_executor_module.BACKGROUND_SESSION_FACTORY = TestSessionLocal

    original_execute_legal_research = legal_research_module.execute_legal_research
    legal_research_module.execute_legal_research = lambda research_run_id: None

    files_before = _snapshot_upload_files()
    dirs_before = _snapshot_upload_dirs()

    try:
        yield
    finally:
        app.dependency_overrides.clear()
        documents_module.BACKGROUND_SESSION_FACTORY = original_background_session_factory

        research_executor_module.BACKGROUND_SESSION_FACTORY = original_research_session_factory

        legal_research_module.execute_legal_research = original_execute_legal_research

        Base.metadata.drop_all(bind=test_engine)

        files_after = _snapshot_upload_files()
        dirs_after = _snapshot_upload_dirs()

        test_created_files = files_after - files_before
        _remove_files(test_created_files)

        test_created_dirs = dirs_after - dirs_before
        _remove_empty_new_dirs(test_created_dirs)
