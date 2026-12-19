from fastapi.testclient import TestClient

from main import app
from tests.conftest import TestSessionLocal
from tests.test_latest_case_analysis_api import (
    _register_and_create_case,
    _save_analysis,
)

from models.case_fact import CaseFact
from models.legal_issue import LegalIssue
from models.legal_authority import LegalAuthority
from models.case_contradiction import CaseContradiction
from models.judgment import Judgment
from models.precedent import Precedent

client = TestClient(app)


def test_strength_assessment_returns_scoped_read_only_assessment():
    token, case_id = _register_and_create_case()
    headers = {"Authorization": f"Bearer {token}"}
    db = TestSessionLocal()

    try:
        old_run_id = _save_analysis(
            db, case_id, "Older analysis", include_records=False
        )
        latest_run_id = _save_analysis(
            db, case_id, "Latest analysis", include_records=True
        )

        db.add(
            CaseFact(
                case_id=case_id,
                fact_text="Old analysis fact",
                ai_analysis_run_id=old_run_id,
            )
        )

        issue = LegalIssue(
            case_id=case_id,
            ai_analysis_run_id=latest_run_id,
            title="Assessment validity",
            issue_question="Was the assessment made lawfully?",
        )
        db.add(issue)
        db.flush()

        db.add(
            LegalIssue(
                case_id=case_id,
                ai_analysis_run_id=old_run_id,
                title="Old issue",
                issue_question="Old analysis issue?",
            )
        )

        db.add(
            LegalAuthority(
                case_id=case_id,
                legal_issue_id=issue.id,
                law_name="Income Tax Ordinance, 2001",
                provision_type="section",
                provision_number="122",
                verification_status="unverified",
            )
        )

        db.add(
            CaseContradiction(
                case_id=case_id,
                ai_analysis_run_id=latest_run_id,
                conflict_type="numeric_discrepancy",
                source_a_type="fact",
                source_a_record_id=1,
                source_a_text="Amount stated as PKR 10 million",
                source_b_type="fact",
                source_b_record_id=2,
                source_b_text="Amount stated as PKR 12 million",
                explanation="The two records state different amounts.",
                severity="medium",
                review_status="needs_review",
            )
        )

        precedent_data = [
            ("supporting", "approved"),
            ("adverse", "corrected"),
            ("supporting", "pending"),
            ("adverse", "rejected"),
        ]

        for index, (classification, review_status) in enumerate(
            precedent_data, start=1
        ):
            judgment = Judgment(
                title=f"Test judgment {index}",
                court="High Court",
            )
            db.add(judgment)
            db.flush()

            db.add(
                Precedent(
                    case_id=case_id,
                    legal_issue_id=issue.id,
                    judgment_id=judgment.id,
                    classification=classification,
                    lawyer_review_status=review_status,
                    reasoning="Test reasoning for precedent classification.",
                )
            )

        db.commit()

        before_counts = {
            "facts": db.query(CaseFact).filter(
                CaseFact.case_id == case_id
            ).count(),
            "issues": db.query(LegalIssue).filter(
                LegalIssue.case_id == case_id
            ).count(),
            "authorities": db.query(LegalAuthority).filter(
                LegalAuthority.case_id == case_id
            ).count(),
            "contradictions": db.query(CaseContradiction).filter(
                CaseContradiction.case_id == case_id
            ).count(),
            "precedents": db.query(Precedent).filter(
                Precedent.case_id == case_id
            ).count(),
        }
    finally:
        db.close()

    response = client.get(
        f"/cases/{case_id}/strength-assessment",
        headers=headers,
    )

    assert response.status_code == 200, response.text
    data = response.json()

    assert data["case_id"] == case_id
    assert data["analysis_run_id"] == latest_run_id
    assert data["assessment_type"] == "deterministic_preliminary_assessment"
    assert data["overall_rating"] in {
        "Insufficient evidence",
        "Needs review",
        "Mixed / contested",
        "Better supported",
    }

    counts = data["counts"]
    assert counts["facts"] == 1
    assert counts["claims_and_defences"] == 1
    assert counts["legal_issues"] == 1
    assert counts["case_wide_authorities"] == 1
    assert counts["authorities_needing_verification"] == 1
    assert counts["supporting_precedents"] == 1
    assert counts["adverse_precedents"] == 1
    assert counts["pending_precedents"] == 1
    assert counts["rejected_precedents_excluded"] == 1
    assert counts["possible_discrepancies_needing_review"] == 1

    assert len(data["legal_issues"]) == 1
    assert data["legal_issues"][0]["title"] == "Assessment validity"

    assert len(data["precedent_review"]["supporting"]) == 1
    assert len(data["precedent_review"]["adverse"]) == 1
    assert len(data["precedent_review"]["pending"]) == 1
    assert len(data["precedent_review"]["rejected_excluded"]) == 1

    assert len(data["contradiction_review"]["needs_review"]) == 1
    assert any(
        "decision-support only" in note
        for note in data["scope_notes"]
    )

    db = TestSessionLocal()
    try:
        after_counts = {
            "facts": db.query(CaseFact).filter(
                CaseFact.case_id == case_id
            ).count(),
            "issues": db.query(LegalIssue).filter(
                LegalIssue.case_id == case_id
            ).count(),
            "authorities": db.query(LegalAuthority).filter(
                LegalAuthority.case_id == case_id
            ).count(),
            "contradictions": db.query(CaseContradiction).filter(
                CaseContradiction.case_id == case_id
            ).count(),
            "precedents": db.query(Precedent).filter(
                Precedent.case_id == case_id
            ).count(),
        }
        assert after_counts == before_counts
    finally:
        db.close()


def test_strength_assessment_returns_404_without_completed_analysis():
    token, case_id = _register_and_create_case()
    headers = {"Authorization": f"Bearer {token}"}

    response = client.get(
        f"/cases/{case_id}/strength-assessment",
        headers=headers,
    )

    assert response.status_code == 404


def test_strength_assessment_rejects_unauthenticated_request():
    _, case_id = _register_and_create_case()

    response = client.get(
        f"/cases/{case_id}/strength-assessment"
    )

    assert response.status_code == 401


def test_strength_assessment_rejects_another_users_case():
    _, case_id = _register_and_create_case()
    other_token, _ = _register_and_create_case()

    response = client.get(
        f"/cases/{case_id}/strength-assessment",
        headers={"Authorization": f"Bearer {other_token}"},
    )

    assert response.status_code == 404
