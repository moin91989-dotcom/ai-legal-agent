from fastapi.testclient import TestClient

from main import app
from tests.conftest import TestSessionLocal
from tests.test_latest_case_analysis_api import (
    _register_and_create_case,
    _save_analysis,
)

from models.case_fact import CaseFact
from models.case_claim import CaseClaim
from models.case_event import CaseEvent
from models.legal_issue import LegalIssue
from models.case_contradiction import CaseContradiction
from models.legal_authority import LegalAuthority
from models.precedent import Precedent

client = TestClient(app)


def _case_record_counts(db, case_id):
    models = (
        CaseFact,
        CaseClaim,
        CaseEvent,
        LegalIssue,
        CaseContradiction,
        LegalAuthority,
        Precedent,
    )
    return {
        model.__name__: db.query(model).filter(
            model.case_id == case_id
        ).count()
        for model in models
    }


def test_lawyer_preparation_returns_latest_scoped_read_only_brief():
    token, case_id = _register_and_create_case()
    headers = {"Authorization": f"Bearer {token}"}
    db = TestSessionLocal()

    try:
        _save_analysis(
            db, case_id, "Older analysis", include_records=False
        )
        latest_run_id = _save_analysis(
            db, case_id, "Latest analysis", include_records=True
        )
        before_counts = _case_record_counts(db, case_id)
    finally:
        db.close()

    response = client.get(
        f"/cases/{case_id}/lawyer-preparation",
        headers=headers,
    )

    assert response.status_code == 200, response.text
    data = response.json()

    assert data["case_id"] == case_id
    assert data["analysis_run_id"] == latest_run_id

    expected_sections = {
        "summary",
        "counts",
        "legal_issues",
        "facts_for_hearing",
        "claims_and_defences",
        "chronology",
        "questions_for_counsel",
        "oral_submission_preparation",
        "precedent_review",
        "evidence_and_verification_checklist",
        "possible_discrepancies",
        "hearing_checklist",
        "scope_notes",
    }
    assert expected_sections.issubset(data.keys())

    for section in (
        "legal_issues",
        "facts_for_hearing",
        "claims_and_defences",
        "chronology",
        "questions_for_counsel",
        "oral_submission_preparation",
        "evidence_and_verification_checklist",
        "possible_discrepancies",
        "hearing_checklist",
        "scope_notes",
    ):
        assert isinstance(data[section], list), section

    db = TestSessionLocal()
    try:
        after_counts = _case_record_counts(db, case_id)
        assert after_counts == before_counts
    finally:
        db.close()


def test_lawyer_preparation_returns_404_without_completed_analysis():
    token, case_id = _register_and_create_case()

    response = client.get(
        f"/cases/{case_id}/lawyer-preparation",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 404


def test_lawyer_preparation_rejects_unauthenticated_request():
    _, case_id = _register_and_create_case()

    response = client.get(
        f"/cases/{case_id}/lawyer-preparation"
    )

    assert response.status_code == 401


def test_lawyer_preparation_rejects_another_users_case():
    _, case_id = _register_and_create_case()
    other_token, _ = _register_and_create_case()

    response = client.get(
        f"/cases/{case_id}/lawyer-preparation",
        headers={"Authorization": f"Bearer {other_token}"},
    )

    assert response.status_code == 404
