import uuid
from datetime import date

from fastapi.testclient import TestClient

from main import app
from tests.conftest import TestSessionLocal
from models.ai_analysis_run import AIAnalysisRun
from models.case_summary import CaseSummary
from models.case_party import CaseParty
from models.case_fact import CaseFact
from models.case_event import CaseEvent
from models.case_claim import CaseClaim
from models.document import Document

client = TestClient(app)


def _register_and_create_case():
    email = f"latest_analysis_{uuid.uuid4().hex[:10]}@example.com"
    password = "TestPassword123!"

    register = client.post(
        "/auth/register",
        json={
            "name": "Analysis Test User",
            "email": email,
            "password": password,
        },
    )
    assert register.status_code == 200, register.text

    login = client.post(
        "/auth/login",
        data={"username": email, "password": password},
    )
    assert login.status_code == 200, login.text

    token = login.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    response = client.post(
        "/cases/",
        params={"case_name": "Latest Analysis Test Case"},
        headers=headers,
    )
    assert response.status_code == 200, response.text

    return token, response.json()["case_id"]


def _save_analysis(db, case_id, summary_text, include_records=False):
    run = AIAnalysisRun(
        case_id=case_id,
        run_type="case_understanding",
        model_name="test-model",
        status="completed",
    )
    db.add(run)
    db.flush()

    summary = CaseSummary(
        case_id=case_id,
        summary_text=summary_text,
        is_current=True,
        ai_analysis_run_id=run.id,
    )
    db.add(summary)

    if include_records:
        document = Document(
            case_id=case_id,
            filename="evidence.pdf",
            file_path="test/evidence.pdf",
            file_type="application/pdf",
            extracted_text="Sample evidence text",
            processing_status="completed",
            is_deleted=False,
        )
        db.add(document)
        db.flush()

        db.add_all([
            CaseParty(
                case_id=case_id,
                name="Ali",
                role="Petitioner",
                description="Petitioner in the case",
                source_document_id=document.id,
                source_snippet="Ali filed the petition",
                page_number=1,
                extraction_confidence=0.95,
                ai_analysis_run_id=run.id,
            ),
            CaseFact(
                case_id=case_id,
                fact_text="Payment was made",
                fact_type="financial",
                source_document_id=document.id,
                source_snippet="Payment receipt",
                page_number=3,
                extraction_confidence=0.90,
                ai_analysis_run_id=run.id,
            ),
            CaseEvent(
                case_id=case_id,
                event_date=date(2024, 5, 10),
                event_description="Second event",
                source_document_id=document.id,
                source_snippet="Event evidence",
                page_number=5,
                extraction_confidence=0.88,
                ai_analysis_run_id=run.id,
            ),
            CaseEvent(
                case_id=case_id,
                event_date=date(2024, 2, 15),
                event_description="First event",
                source_document_id=document.id,
                source_snippet="Earlier evidence",
                page_number=4,
                extraction_confidence=0.92,
                ai_analysis_run_id=run.id,
            ),
            CaseClaim(
                case_id=case_id,
                claim_text="The respondent breached the agreement",
                claim_type="breach",
                source_document_id=document.id,
                source_snippet="Agreement clause",
                page_number=7,
                extraction_confidence=0.85,
                ai_analysis_run_id=run.id,
            ),
        ])

    db.commit()
    return run.id


def test_latest_analysis_endpoint_restores_saved_data_and_orders_events():
    token, case_id = _register_and_create_case()

    db = TestSessionLocal()
    try:
        _save_analysis(db, case_id, "Older summary")

        latest_run_id = _save_analysis(
            db,
            case_id,
            "Latest saved summary",
            include_records=True,
        )
    finally:
        db.close()

    response = client.get(
        f"/cases/{case_id}/analysis/latest",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200, response.text

    data = response.json()
    result = data["result"]

    assert data["case_id"] == case_id
    assert data["analysis_run_id"] == latest_run_id
    assert result["summary"] == "Latest saved summary"

    assert len(result["parties"]) == 1
    assert result["parties"][0]["name"] == "Ali"
    assert result["parties"][0]["source_document"] == "evidence.pdf"
    assert result["parties"][0]["page_number"] == 1

    assert len(result["facts"]) == 1
    assert result["facts"][0]["page_number"] == 3

    assert len(result["events"]) == 2
    assert result["events"][0]["event_date"] == "2024-02-15"
    assert result["events"][1]["event_date"] == "2024-05-10"
    assert result["events"][0]["page_number"] == 4
    assert result["events"][1]["page_number"] == 5

    assert len(result["claims"]) == 1
    assert "breached the agreement" in result["claims"][0]["claim_text"]
    assert result["claims"][0]["page_number"] == 7


def test_latest_analysis_endpoint_rejects_unauthenticated_request():
    _, case_id = _register_and_create_case()

    response = client.get(f"/cases/{case_id}/analysis/latest")

    assert response.status_code == 401


def test_latest_analysis_endpoint_rejects_another_users_case():
    owner_token, case_id = _register_and_create_case()
    other_user_token, _ = _register_and_create_case()

    db = TestSessionLocal()
    try:
        _save_analysis(db, case_id, "Private case summary")
    finally:
        db.close()

    response = client.get(
        f"/cases/{case_id}/analysis/latest",
        headers={"Authorization": f"Bearer {other_user_token}"},
    )

    assert response.status_code == 404, response.text


def test_latest_analysis_endpoint_returns_404_when_no_analysis_exists():
    token, case_id = _register_and_create_case()

    response = client.get(
        f"/cases/{case_id}/analysis/latest",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 404, response.text

def test_case_timeline_returns_chronological_and_undated_events():
    token, case_id = _register_and_create_case()

    db = TestSessionLocal()
    try:
        _save_analysis(db, case_id, "Older analysis")

        latest_run_id = _save_analysis(
            db,
            case_id,
            "Latest analysis",
            include_records=True,
        )

        document = (
            db.query(Document)
            .filter(Document.case_id == case_id)
            .first()
        )

        db.add(
            CaseEvent(
                case_id=case_id,
                event_date=None,
                event_description="Date requires verification",
                source_document_id=document.id,
                source_snippet="Undated event evidence",
                page_number=8,
                extraction_confidence=0.75,
                ai_analysis_run_id=latest_run_id,
            )
        )
        db.commit()
    finally:
        db.close()

    response = client.get(
        f"/cases/{case_id}/timeline",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200, response.text

    data = response.json()

    assert data["case_id"] == case_id
    assert data["analysis_run_id"] == latest_run_id
    assert data["total_events"] == 3

    dated = data["dated_events"]
    undated = data["undated_events"]

    assert len(dated) == 2
    assert dated[0]["event_date"] == "2024-02-15"
    assert dated[1]["event_date"] == "2024-05-10"

    assert dated[0]["event_description"] == "First event"
    assert dated[0]["source_document"] == "evidence.pdf"
    assert dated[0]["page_number"] == 4
    assert dated[0]["source_snippet"] == "Earlier evidence"

    assert len(undated) == 1
    assert undated[0]["event_date"] is None
    assert undated[0]["event_description"] == "Date requires verification"
    assert undated[0]["page_number"] == 8


def test_case_timeline_rejects_unauthenticated_request():
    _, case_id = _register_and_create_case()

    response = client.get(f"/cases/{case_id}/timeline")

    assert response.status_code == 401


def test_case_timeline_rejects_another_users_case():
    _, case_id = _register_and_create_case()
    other_user_token, _ = _register_and_create_case()

    response = client.get(
        f"/cases/{case_id}/timeline",
        headers={"Authorization": f"Bearer {other_user_token}"},
    )

    assert response.status_code == 404
