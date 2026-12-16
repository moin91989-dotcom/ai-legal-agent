import uuid

from fastapi.testclient import TestClient

from main import app
from tests.conftest import TestSessionLocal
from models.case import Case
from models.judgment import Judgment
from models.legal_issue import LegalIssue
from models.precedent import Precedent

client = TestClient(app)


def _user():
    email = f"precedent_{uuid.uuid4().hex[:10]}@example.com"
    password = "TestPassword123!"
    response = client.post("/auth/register", json={
        "name": "Precedent Test User",
        "email": email,
        "password": password,
    })
    assert response.status_code == 200, response.text
    login = client.post("/auth/login", data={
        "username": email,
        "password": password,
    })
    assert login.status_code == 200, login.text
    return response.json()["user_id"], login.json()["access_token"]


def _records(user_id):
    db = TestSessionLocal()
    try:
        case = Case(
            user_id=user_id,
            case_name="Precedent Test Case",
            is_deleted=False,
        )
        db.add(case)
        db.commit()
        db.refresh(case)

        issue = LegalIssue(
            case_id=case.id,
            title="Fair trial",
            issue_question="Whether fair trial right was violated?",
        )
        judgment = Judgment(
            title="Test Judgment",
            court="Supreme Court of Pakistan",
            citation="2024 SCMR 100",
        )
        db.add_all([issue, judgment])
        db.commit()
        db.refresh(issue)
        db.refresh(judgment)
        return case.id, issue.id, judgment.id
    finally:
        db.close()


def _payload(case_id, issue_id, judgment_id):
    return {
        "case_id": case_id,
        "legal_issue_id": issue_id,
        "judgment_id": judgment_id,
        "classification": "supporting",
        "reasoning": "Relevant to fair trial issue.",
        "fact_similarity": 80,
        "issue_similarity": 90,
        "confidence": 0.85,
    }


def test_create_list_and_review_precedent():
    user_id, token = _user()
    case_id, issue_id, judgment_id = _records(user_id)
    headers = {"Authorization": f"Bearer {token}"}

    created = client.post(
        "/precedents/",
        json=_payload(case_id, issue_id, judgment_id),
        headers=headers,
    )
    assert created.status_code == 201, created.text
    precedent_id = created.json()["id"]
    assert created.json()["lawyer_review_status"] == "pending"

    listed = client.get(
        f"/precedents/cases/{case_id}?legal_issue_id={issue_id}",
        headers=headers,
    )
    assert listed.status_code == 200, listed.text
    assert len(listed.json()) == 1

    reviewed = client.patch(
        f"/precedents/{precedent_id}/review",
        json={
            "lawyer_review_status": "approved",
            "lawyer_notes": "Verified by lawyer.",
        },
        headers=headers,
    )
    assert reviewed.status_code == 200, reviewed.text
    assert reviewed.json()["lawyer_review_status"] == "approved"


def test_duplicate_precedent_is_rejected():
    user_id, token = _user()
    case_id, issue_id, judgment_id = _records(user_id)
    headers = {"Authorization": f"Bearer {token}"}
    payload = _payload(case_id, issue_id, judgment_id)

    first = client.post("/precedents/", json=payload, headers=headers)
    assert first.status_code == 201, first.text

    second = client.post("/precedents/", json=payload, headers=headers)
    assert second.status_code == 409


def test_precedent_endpoints_require_authentication():
    response = client.get("/precedents/cases/1")
    assert response.status_code == 401


def test_other_users_cannot_create_or_list_precedents():
    owner_id, owner_token = _user()
    case_id, issue_id, judgment_id = _records(owner_id)
    _, other_token = _user()

    headers = {"Authorization": f"Bearer {other_token}"}
    created = client.post(
        "/precedents/",
        json=_payload(case_id, issue_id, judgment_id),
        headers=headers,
    )
    assert created.status_code == 404

    listed = client.get(
        f"/precedents/cases/{case_id}",
        headers=headers,
    )
    assert listed.status_code == 404


def test_reject_precedent_review():
    user_id, token = _user()
    case_id, issue_id, judgment_id = _records(user_id)
    headers = {"Authorization": f"Bearer {token}"}

    created = client.post(
        "/precedents/",
        json=_payload(case_id, issue_id, judgment_id),
        headers=headers,
    )
    assert created.status_code == 201, created.text
    precedent_id = created.json()["id"]

    response = client.patch(
        f"/precedents/{precedent_id}/review",
        json={
            "lawyer_review_status": "rejected",
            "lawyer_notes": "Not relevant to the legal issue.",
        },
        headers=headers,
    )

    assert response.status_code == 200, response.text
    assert response.json()["lawyer_review_status"] == "rejected"


def test_correct_precedent_classification():
    user_id, token = _user()
    case_id, issue_id, judgment_id = _records(user_id)
    headers = {"Authorization": f"Bearer {token}"}

    created = client.post(
        "/precedents/",
        json=_payload(case_id, issue_id, judgment_id),
        headers=headers,
    )
    assert created.status_code == 201, created.text
    precedent_id = created.json()["id"]

    response = client.patch(
        f"/precedents/{precedent_id}/review",
        json={
            "lawyer_review_status": "corrected",
            "classification": "adverse",
            "lawyer_notes": "Lawyer corrected the classification.",
        },
        headers=headers,
    )

    assert response.status_code == 200, response.text
    assert response.json()["lawyer_review_status"] == "corrected"
    assert response.json()["classification"] == "adverse"


def test_invalid_precedent_review_status_is_rejected():
    user_id, token = _user()
    case_id, issue_id, judgment_id = _records(user_id)
    headers = {"Authorization": f"Bearer {token}"}

    created = client.post(
        "/precedents/",
        json=_payload(case_id, issue_id, judgment_id),
        headers=headers,
    )
    assert created.status_code == 201, created.text
    precedent_id = created.json()["id"]

    response = client.patch(
        f"/precedents/{precedent_id}/review",
        json={"lawyer_review_status": "invalid"},
        headers=headers,
    )

    assert response.status_code == 422

def test_review_endpoint_rejects_missing_status_and_ignores_ai_fields():
    user_id, token = _user()
    case_id, issue_id, judgment_id = _records(user_id)
    headers = {"Authorization": f"Bearer {token}"}

    created = client.post(
        "/precedents/",
        json=_payload(case_id, issue_id, judgment_id),
        headers=headers,
    )
    assert created.status_code == 201, created.text
    precedent_id = created.json()["id"]

    missing_status = client.patch(
        f"/precedents/{precedent_id}/review",
        json={"lawyer_notes": "Review note without a status."},
        headers=headers,
    )
    assert missing_status.status_code == 422

    response = client.patch(
        f"/precedents/{precedent_id}/review",
        json={
            "lawyer_review_status": "approved",
            "lawyer_notes": "Reviewed by lawyer.",
            "confidence": 0.01,
            "reasoning": "Injected replacement reasoning.",
            "fact_similarity": 1,
            "issue_similarity": 1,
            "authority_level": "injected",
        },
        headers=headers,
    )

    assert response.status_code == 200, response.text
    data = response.json()

    assert data["lawyer_review_status"] == "approved"
    assert data["lawyer_notes"] == "Reviewed by lawyer."
    assert data["confidence"] == 0.85
    assert data["reasoning"] == "Relevant to fair trial issue."
    assert data["fact_similarity"] == 80
    assert data["issue_similarity"] == 90
    assert data["authority_level"] is None
