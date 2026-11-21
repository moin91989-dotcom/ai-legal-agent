
import json

from tests.conftest import TestSessionLocal
from models.user import User
from models.case import Case
from models.legal_issue import LegalIssue
from models.research_run import ResearchRun
from models.research_query import ResearchQuery
from models.legal_authority import LegalAuthority

from services.legal_research import research_executor


def _create_research_records():
    db = TestSessionLocal()

    user = User(
        name="Executor Test User",
        email="executor_test@example.com",
        password_hash="test-hash",
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    case = Case(
        user_id=user.id,
        case_name="Executor Test Case",
        description="A test case for legislation research.",
    )
    db.add(case)
    db.commit()
    db.refresh(case)

    issue = LegalIssue(
        case_id=case.id,
        title="Fundamental rights",
        issue_question="Whether the right to fair trial was violated?",
        description="Constitutional rights issue.",
        priority=2,
        confidence=0.9,
        status="proposed",
    )
    db.add(issue)
    db.commit()
    db.refresh(issue)

    run = ResearchRun(
        case_id=case.id,
        user_id=user.id,
        status="queued",
        progress=0,
        current_stage="queued",
        research_config=json.dumps({"jurisdiction": "Pakistan"}),
    )
    db.add(run)
    db.commit()
    db.refresh(run)

    ids = {
        "user_id": user.id,
        "case_id": case.id,
        "issue_id": issue.id,
        "run_id": run.id,
    }

    db.close()
    return ids


def test_executor_completes_and_saves_research(monkeypatch):
    ids = _create_research_records()

    research_executor.BACKGROUND_SESSION_FACTORY = TestSessionLocal

    monkeypatch.setattr(
        research_executor,
        "build_legal_search_queries",
        lambda issues: [
            {
                "issue_index": 0,
                "query_text": "Article 10A fair trial",
                "query_type": "legislation",
            }
        ],
    )

    monkeypatch.setattr(
        research_executor,
        "search_pakistan_code",
        lambda *args, **kwargs: [
            {
                "title": "Constitution of Pakistan",
                "description": "Article 10A provides right to fair trial.",
                "source_url": "https://www.pakistancode.gov.pk/english/test-constitution",
                "source_name": "Pakistan Code",
            }
        ],
    )

    monkeypatch.setattr(
        research_executor,
        "fetch_legislation_pdf_url",
        lambda url: "https://www.pakistancode.gov.pk/pdffiles/test.pdf",
    )

    monkeypatch.setattr(
        research_executor,
        "download_legal_pdf",
        lambda url: b"fake-pdf-content",
    )

    monkeypatch.setattr(
        research_executor,
        "extract_article_from_pdf",
        lambda content, article_number: {
            "article_number": article_number,
            "provision_text": "Right to fair trial and due process.",
            "raw_provision_text": "Right to fair trial and due process.",
            "start_page": 1,
            "end_page": 1,
            "verification_status": "unverified",
        },
    )

    research_executor.execute_legal_research(ids["run_id"])

    db = TestSessionLocal()

    try:
        run = db.query(ResearchRun).filter_by(id=ids["run_id"]).first()
        issue = db.query(LegalIssue).filter_by(id=ids["issue_id"]).first()

        queries = (
            db.query(ResearchQuery)
            .filter_by(research_run_id=ids["run_id"])
            .all()
        )

        authorities = (
            db.query(LegalAuthority)
            .filter_by(case_id=ids["case_id"])
            .all()
        )

        assert run.status == "completed"
        assert run.progress == 100
        assert run.current_stage == "completed"

        assert len(queries) == 1
        assert queries[0].provider == "pakistan_code"
        assert queries[0].results_count == 1

        assert len(authorities) == 1
        assert authorities[0].provision_number == "10A"
        assert authorities[0].verification_status == "unverified"
        assert authorities[0].provision_text == (
            "Right to fair trial and due process."
        )

        assert issue.status == "proposed"

        config = json.loads(run.research_config)
        assert config["generated_queries"] == 1
        assert config["saved_authorities"] == 1

    finally:
        db.close()


def test_executor_fails_when_no_legal_issues_exist():
    db = TestSessionLocal()

    user = User(
        name="No Issue Test User",
        email="no_issue_test@example.com",
        password_hash="test-hash",
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    case = Case(
        user_id=user.id,
        case_name="Case Without Issues",
    )
    db.add(case)
    db.commit()
    db.refresh(case)

    run = ResearchRun(
        case_id=case.id,
        user_id=user.id,
        status="queued",
    )
    db.add(run)
    db.commit()
    db.refresh(run)

    run_id = run.id
    db.close()

    research_executor.execute_legal_research(run_id)

    db = TestSessionLocal()

    try:
        run = db.query(ResearchRun).filter_by(id=run_id).first()

        assert run.status == "failed"
        assert run.current_stage == "failed"
        assert "No legal issues found" in run.error_message

    finally:
        db.close()
