from datetime import date

from fastapi.testclient import TestClient

from main import app
from tests.conftest import TestSessionLocal
from tests.test_latest_case_analysis_api import (
    _register_and_create_case,
    _save_analysis,
)
from models.case_event import CaseEvent
from models.case_fact import CaseFact
from models.document import Document
from models.case_contradiction import CaseContradiction

client = TestClient(app)


def test_detect_and_get_contradictions_with_provenance():
    token, case_id = _register_and_create_case()
    headers = {"Authorization": f"Bearer {token}"}
    db = TestSessionLocal()

    try:
        run_id = _save_analysis(
            db, case_id, "Contradiction API test", include_records=True
        )
        document = (
            db.query(Document)
            .filter(Document.case_id == case_id)
            .first()
        )

        db.add_all([
            CaseEvent(
                case_id=case_id,
                event_date=date(2024, 1, 10),
                event_description="The company submitted its tax return",
                source_document_id=document.id,
                source_snippet="Submission record A",
                page_number=10,
                extraction_confidence=0.95,
                ai_analysis_run_id=run_id,
            ),
            CaseEvent(
                case_id=case_id,
                event_date=date(2024, 1, 15),
                event_description="The company submitted its tax return",
                source_document_id=document.id,
                source_snippet="Submission record B",
                page_number=12,
                extraction_confidence=0.88,
                ai_analysis_run_id=run_id,
            ),
            CaseFact(
                case_id=case_id,
                fact_text="Total bank credits were PKR 172,000,000",
                fact_type="financial",
                source_document_id=document.id,
                source_snippet="Bank statement",
                page_number=20,
                extraction_confidence=0.94,
                ai_analysis_run_id=run_id,
            ),
            CaseFact(
                case_id=case_id,
                fact_text="Total bank credits were PKR 160,000,000",
                fact_type="financial",
                source_document_id=document.id,
                source_snippet="Assessment order",
                page_number=25,
                extraction_confidence=0.86,
                ai_analysis_run_id=run_id,
            ),
        ])
        db.commit()
    finally:
        db.close()

    response = client.post(
        f"/cases/{case_id}/contradictions/detect",
        headers=headers,
    )

    assert response.status_code == 200, response.text
    data = response.json()

    assert data["case_id"] == case_id
    assert data["analysis_run_id"] == run_id
    assert data["newly_detected"] == 2
    assert data["total_contradictions"] == 2

    by_type = {
        item["conflict_type"]: item
        for item in data["contradictions"]
    }

    date_item = by_type["date_discrepancy"]
    assert date_item["review_status"] == "needs_review"
    assert date_item["source_a"]["document_name"] == "evidence.pdf"
    assert date_item["source_a"]["page_number"] == 10
    assert date_item["source_b"]["page_number"] == 12
    assert date_item["source_a"]["snippet"] == "Submission record A"
    assert date_item["source_b"]["snippet"] == "Submission record B"

    numeric_item = by_type["numeric_discrepancy"]
    assert numeric_item["source_a"]["page_number"] == 20
    assert numeric_item["source_b"]["page_number"] == 25
    assert "172,000,000" in numeric_item["source_a"]["text"]
    assert "160,000,000" in numeric_item["source_b"]["text"]

    repeated = client.post(
        f"/cases/{case_id}/contradictions/detect",
        headers=headers,
    )
    assert repeated.status_code == 200, repeated.text
    assert repeated.json()["newly_detected"] == 0
    assert repeated.json()["total_contradictions"] == 2

    get_response = client.get(
        f"/cases/{case_id}/contradictions",
        headers=headers,
    )
    assert get_response.status_code == 200, get_response.text
    assert get_response.json()["total_contradictions"] == 2
    assert get_response.json()["analysis_run_id"] == run_id


def test_get_contradictions_does_not_create_records():
    token, case_id = _register_and_create_case()
    headers = {"Authorization": f"Bearer {token}"}
    db = TestSessionLocal()

    try:
        run_id = _save_analysis(
            db, case_id, "Read-only GET test", include_records=True
        )
    finally:
        db.close()

    response = client.get(
        f"/cases/{case_id}/contradictions",
        headers=headers,
    )

    assert response.status_code == 200, response.text
    assert response.json()["analysis_run_id"] == run_id
    assert response.json()["total_contradictions"] == 0

    db = TestSessionLocal()
    try:
        count = (
            db.query(CaseContradiction)
            .filter(
                CaseContradiction.case_id == case_id,
                CaseContradiction.ai_analysis_run_id == run_id,
            )
            .count()
        )
        assert count == 0
    finally:
        db.close()


def test_contradiction_endpoints_reject_unauthenticated_requests():
    _, case_id = _register_and_create_case()

    detect_response = client.post(
        f"/cases/{case_id}/contradictions/detect"
    )
    get_response = client.get(
        f"/cases/{case_id}/contradictions"
    )

    assert detect_response.status_code == 401
    assert get_response.status_code == 401


def test_contradiction_endpoints_reject_another_users_case():
    _, case_id = _register_and_create_case()
    other_token, _ = _register_and_create_case()
    headers = {"Authorization": f"Bearer {other_token}"}

    detect_response = client.post(
        f"/cases/{case_id}/contradictions/detect",
        headers=headers,
    )
    get_response = client.get(
        f"/cases/{case_id}/contradictions",
        headers=headers,
    )

    assert detect_response.status_code == 404
    assert get_response.status_code == 404


def test_contradiction_endpoints_return_404_without_completed_analysis():
    token, case_id = _register_and_create_case()
    headers = {"Authorization": f"Bearer {token}"}

    detect_response = client.post(
        f"/cases/{case_id}/contradictions/detect",
        headers=headers,
    )
    get_response = client.get(
        f"/cases/{case_id}/contradictions",
        headers=headers,
    )

    assert detect_response.status_code == 404
    assert get_response.status_code == 404
