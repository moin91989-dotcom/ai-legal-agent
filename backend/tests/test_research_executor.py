
import json

from tests.conftest import TestSessionLocal
from models.user import User
from models.case import Case
from models.legal_issue import LegalIssue
from models.research_run import ResearchRun
from models.research_query import ResearchQuery
from models.legal_authority import LegalAuthority
from models.judgment import Judgment
from models.judgment_analysis import JudgmentAnalysis

from services.legal_research import research_executor


def _create_research_records(email="executor_test@example.com"):
    db = TestSessionLocal()

    user = User(
        name="Executor Test User",
        email=email,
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
        "build_judgment_search_queries",
        lambda issues: [],
    )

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


def test_executor_saves_local_judgment_analysis(monkeypatch):
    ids = _create_research_records(
        email="executor_judgment_test@example.com"
    )
    research_executor.BACKGROUND_SESSION_FACTORY = TestSessionLocal

    db = TestSessionLocal()
    try:
        judgment = Judgment(
            title="Fair Trial Constitutional Judgment",
            citation="2024 SCMR 100",
            court="Supreme Court of Pakistan",
            judgment_text=("The right to fair trial and due process "
                           "must be protected by courts. " * 20),
            verification_status="unverified",
        )
        db.add(judgment)
        db.commit()
        db.refresh(judgment)
        judgment_id = judgment.id
    finally:
        db.close()

    monkeypatch.setattr(
        research_executor,
        "build_legal_search_queries",
        lambda issues: [{
            "issue_index": 0,
            "query_text": "Article 10A fair trial",
            "query_type": "legislation",
        }],
    )
    monkeypatch.setattr(
        research_executor,
        "build_judgment_search_queries",
        lambda issues: [{
            "issue_index": 0,
            "query_text": "fair trial constitutional judgment",
            "query_type": "judgment",
        }],
    )
    monkeypatch.setattr(
        research_executor,
        "search_pakistan_code",
        lambda *args, **kwargs: [],
    )
    monkeypatch.setattr(
        research_executor,
        "search_local_judgments",
        lambda db, query, limit=20: [{
            "judgment_id": judgment_id,
            "title": "Fair Trial Constitutional Judgment",
            "has_full_text": True,
            "relevance_score": 0.8,
            "provider": "local_judgments",
        }],
    )
    monkeypatch.setattr(
        research_executor,
        "search_external_judgments",
        lambda query, limit=10: [{
            "external_case_id": "external-123",
            "title": "External MCP Case",
            "snippet": "Transient external case result",
            "provider": "pakistan_case_law_mcp",
            "is_external_reference": True,
        }],
    )
    monkeypatch.setattr(
        research_executor,
        "analyze_judgment",
        lambda **kwargs: {
            "summary": "Fair trial judgment summary.",
            "legal_issues": "Fair trial and due process.",
            "parties_arguments": "Arguments recorded in judgment.",
            "court_reasoning": "Court considered constitutional safeguards.",
            "holding": "Fair trial protections must be respected.",
            "legal_principles": "Due process is constitutionally protected.",
            "relevant_paragraphs": "Paragraph 12.",
        },
    )

    research_executor.execute_legal_research(ids["run_id"])

    db = TestSessionLocal()
    try:
        run = db.query(ResearchRun).filter_by(id=ids["run_id"]).first()

        analyses = (
            db.query(JudgmentAnalysis)
            .filter_by(
                judgment_id=judgment_id,
                research_run_id=ids["run_id"],
                legal_issue_id=ids["issue_id"],
            )
            .all()
        )

        queries = (
            db.query(ResearchQuery)
            .filter_by(research_run_id=ids["run_id"])
            .all()
        )

        assert run.status == "completed"
        assert len(analyses) == 1
        assert analyses[0].summary == "Fair trial judgment summary."
        assert analyses[0].analysis_status == "completed"

        providers = {query.provider: query.results_count for query in queries}
        assert providers["pakistan_code"] == 0
        assert providers["local_judgments"] == 1
        assert providers["pakistan_case_law_mcp"] == 1

        external_saved = (
            db.query(Judgment)
            .filter_by(title="External MCP Case")
            .first()
        )
        assert external_saved is None

        config = json.loads(run.research_config)
        assert config["judgment_queries"] == 1
        assert config["local_judgment_results"] == 1
        assert config["external_judgment_results"] == 1
        assert config["saved_judgment_analyses"] == 1

    finally:
        db.close()
