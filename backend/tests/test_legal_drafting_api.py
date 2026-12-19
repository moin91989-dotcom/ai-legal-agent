from fastapi.testclient import TestClient

from main import app
from tests.conftest import TestSessionLocal
from tests.test_latest_case_analysis_api import (
    _register_and_create_case,
    _save_analysis,
)

from models.case_fact import CaseFact
from models.case_claim import CaseClaim
from models.legal_issue import LegalIssue
from models.legal_authority import LegalAuthority

client = TestClient(app)

DRAFT_TYPES = (
    "constitutional_petition",
    "written_reply",
    "legal_application",
    "legal_notice",
)


def _counts(db, case_id):
    models = (CaseFact, CaseClaim, LegalIssue, LegalAuthority)
    return {
        model.__name__: db.query(model).filter(
            model.case_id == case_id
        ).count()
        for model in models
    }


def test_legal_draft_supports_all_templates_and_is_read_only():
    token, case_id = _register_and_create_case()
    headers = {"Authorization": f"Bearer {token}"}
    db = TestSessionLocal()

    try:
        _save_analysis(db, case_id, "Older analysis", include_records=False)
        latest_run_id = _save_analysis(
            db, case_id, "Latest analysis", include_records=True
        )
        before = _counts(db, case_id)
    finally:
        db.close()

    for draft_type in DRAFT_TYPES:
        response = client.get(
            f"/cases/{case_id}/legal-draft",
            params={"draft_type": draft_type},
            headers=headers,
        )

        assert response.status_code == 200, response.text
        data = response.json()

        assert data["case_id"] == case_id
        assert data["analysis_run_id"] == latest_run_id
        assert data["draft_type"] == draft_type
        assert data["editable"] is True
        assert data["persisted"] is False
        assert isinstance(data["sections"], list)
        assert data["sections"]
        assert isinstance(data["draft_text"], str)
        assert data["draft_text"]
        assert isinstance(data["warnings"], list)
        assert data["generation_method"] == "deterministic_template"

    db = TestSessionLocal()
    try:
        assert _counts(db, case_id) == before
    finally:
        db.close()


def test_legal_draft_rejects_invalid_template():
    token, case_id = _register_and_create_case()
    _save_analysis(
        TestSessionLocal(), case_id, "Latest analysis", include_records=True
    )

    response = client.get(
        f"/cases/{case_id}/legal-draft",
        params={"draft_type": "invented_template"},
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 400


def test_legal_draft_returns_404_without_completed_analysis():
    token, case_id = _register_and_create_case()

    response = client.get(
        f"/cases/{case_id}/legal-draft",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 404


def test_legal_draft_rejects_unauthenticated_request():
    _, case_id = _register_and_create_case()

    response = client.get(f"/cases/{case_id}/legal-draft")

    assert response.status_code == 401


def test_legal_draft_rejects_another_users_case():
    _, case_id = _register_and_create_case()
    other_token, _ = _register_and_create_case()

    response = client.get(
        f"/cases/{case_id}/legal-draft",
        headers={"Authorization": f"Bearer {other_token}"},
    )

    assert response.status_code == 404
