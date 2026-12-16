import uuid

import pytest

from tests.conftest import TestSessionLocal
from models.user import User
from models.case import Case
from models.legal_issue import LegalIssue
from models.judgment import Judgment
from models.precedent import Precedent
from services.legal_research import precedent_persistence


@pytest.fixture
def precedent_records():
    db = TestSessionLocal()
    suffix = uuid.uuid4().hex[:12]

    try:
        user = User(
            name="Precedent Persistence Test",
            email=f"precedent_persistence_{suffix}@example.com",
            password_hash="test-hash",
        )
        db.add(user)
        db.flush()

        case = Case(
            user_id=user.id,
            case_name="Precedent Persistence Test Case",
            is_deleted=False,
        )
        db.add(case)
        db.flush()

        issue = LegalIssue(
            case_id=case.id,
            title="Fair trial",
            issue_question="Whether the right to fair trial was violated?",
        )
        judgment = Judgment(
            title="Prior Fair Trial Judgment",
            court="Supreme Court of Pakistan",
            citation="2024 SCMR 100",
        )
        db.add_all([issue, judgment])
        db.commit()

        yield db, case.id, issue.id, judgment.id

    finally:
        db.rollback()
        db.close()


def _classification():
    return {
        "classification": "supporting",
        "reasoning": "The prior judgment supports the legal position on this issue.",
        "fact_similarity": 75.0,
        "issue_similarity": 90.0,
        "confidence": 0.85,
    }


def _arguments(case_id, issue_id, judgment_id):
    return {
        "db": None,
        "case_id": case_id,
        "legal_issue_id": issue_id,
        "judgment_id": judgment_id,
        "case_context": {"description": "Fair trial dispute."},
        "issue_context": {"title": "Fair trial"},
        "judgment_metadata": {"title": "Prior judgment"},
        "judgment_analysis": {
            "summary": "The court considered the right to fair trial.",
            "holding": "The petition was allowed.",
        },
    }


def test_persistence_creates_pending_precedent(precedent_records, monkeypatch):
    db, case_id, issue_id, judgment_id = precedent_records

    monkeypatch.setattr(
        precedent_persistence,
        "classify_precedent",
        lambda **kwargs: _classification(),
    )

    args = _arguments(case_id, issue_id, judgment_id)
    args["db"] = db

    result = precedent_persistence.classify_and_persist_precedent(**args)

    assert result["created"] is True

    saved = db.query(Precedent).filter(
        Precedent.id == result["precedent_id"]
    ).first()

    assert saved is not None
    assert saved.classification == "supporting"
    assert saved.lawyer_review_status == "pending"
    assert saved.authority_level is None


def test_persistence_skips_duplicate_precedent(precedent_records, monkeypatch):
    db, case_id, issue_id, judgment_id = precedent_records

    monkeypatch.setattr(
        precedent_persistence,
        "classify_precedent",
        lambda **kwargs: _classification(),
    )

    args = _arguments(case_id, issue_id, judgment_id)
    args["db"] = db

    first = precedent_persistence.classify_and_persist_precedent(**args)
    second = precedent_persistence.classify_and_persist_precedent(**args)

    assert first["created"] is True
    assert second["created"] is False
    assert second["reason"] == "duplicate"

    count = db.query(Precedent).filter(
        Precedent.case_id == case_id,
        Precedent.legal_issue_id == issue_id,
        Precedent.judgment_id == judgment_id,
    ).count()

    assert count == 1


def test_persistence_skips_low_confidence_result(precedent_records, monkeypatch):
    db, case_id, issue_id, judgment_id = precedent_records

    low_confidence = _classification()
    low_confidence["confidence"] = 0.30

    monkeypatch.setattr(
        precedent_persistence,
        "classify_precedent",
        lambda **kwargs: low_confidence,
    )

    args = _arguments(case_id, issue_id, judgment_id)
    args["db"] = db

    result = precedent_persistence.classify_and_persist_precedent(**args)

    assert result["created"] is False
    assert result["reason"] == "low_confidence"

    count = db.query(Precedent).filter(
        Precedent.case_id == case_id,
        Precedent.legal_issue_id == issue_id,
        Precedent.judgment_id == judgment_id,
    ).count()

    assert count == 0


def test_persistence_does_not_save_when_classifier_fails(
    precedent_records,
    monkeypatch,
):
    db, case_id, issue_id, judgment_id = precedent_records

    def fail_classifier(**kwargs):
        raise RuntimeError("Simulated classifier failure")

    monkeypatch.setattr(
        precedent_persistence,
        "classify_precedent",
        fail_classifier,
    )

    args = _arguments(case_id, issue_id, judgment_id)
    args["db"] = db

    with pytest.raises(RuntimeError, match="Simulated"):
        precedent_persistence.classify_and_persist_precedent(**args)

    count = db.query(Precedent).filter(
        Precedent.case_id == case_id,
        Precedent.legal_issue_id == issue_id,
        Precedent.judgment_id == judgment_id,
    ).count()

    assert count == 0
from sqlalchemy.exc import IntegrityError


def test_persistence_handles_concurrent_duplicate_insert(
    precedent_records,
    monkeypatch,
):
    db, case_id, issue_id, judgment_id = precedent_records
    competing_db = TestSessionLocal()

    monkeypatch.setattr(
        precedent_persistence,
        "classify_precedent",
        lambda **kwargs: _classification(),
    )

    args = _arguments(case_id, issue_id, judgment_id)
    args["db"] = db

    original_commit = db.commit
    competing_precedent_id = None

    def commit_with_concurrent_insert():
        nonlocal competing_precedent_id

        competing_precedent = Precedent(
            case_id=case_id,
            legal_issue_id=issue_id,
            judgment_id=judgment_id,
            classification="supporting",
            reasoning="Saved by a concurrent request before this transaction.",
            fact_similarity=75.0,
            issue_similarity=90.0,
            confidence=0.85,
            lawyer_review_status="pending",
        )
        competing_db.add(competing_precedent)
        competing_db.commit()
        competing_precedent_id = competing_precedent.id

        original_commit()

    monkeypatch.setattr(db, "commit", commit_with_concurrent_insert)

    try:
        result = precedent_persistence.classify_and_persist_precedent(
            **args
        )

        assert result["success"] is True
        assert result["created"] is False
        assert result["reason"] == "duplicate"
        assert result["precedent_id"] == competing_precedent_id

        count = db.query(Precedent).filter(
            Precedent.case_id == case_id,
            Precedent.legal_issue_id == issue_id,
            Precedent.judgment_id == judgment_id,
        ).count()

        assert count == 1
    finally:
        competing_db.rollback()
        competing_db.close()

def test_persistence_preserves_lawyer_reviewed_precedent(
    precedent_records,
    monkeypatch,
):
    db, case_id, issue_id, judgment_id = precedent_records

    reviewed = Precedent(
        case_id=case_id,
        legal_issue_id=issue_id,
        judgment_id=judgment_id,
        classification="adverse",
        reasoning="Lawyer-reviewed reasoning.",
        fact_similarity=40.0,
        issue_similarity=85.0,
        confidence=0.91,
        authority_level=None,
        lawyer_review_status="corrected",
        lawyer_notes="Lawyer correction must be preserved.",
    )
    db.add(reviewed)
    db.commit()
    db.refresh(reviewed)

    reviewed_id = reviewed.id

    def classifier_must_not_run(**kwargs):
        raise AssertionError(
            "Classifier must not overwrite an existing reviewed precedent."
        )

    monkeypatch.setattr(
        precedent_persistence,
        "classify_precedent",
        classifier_must_not_run,
    )

    args = _arguments(case_id, issue_id, judgment_id)
    args["db"] = db

    result = precedent_persistence.classify_and_persist_precedent(**args)

    db.refresh(reviewed)

    assert result["created"] is False
    assert result["reason"] == "duplicate"
    assert result["precedent_id"] == reviewed_id
    assert reviewed.classification == "adverse"
    assert reviewed.reasoning == "Lawyer-reviewed reasoning."
    assert reviewed.confidence == 0.91
    assert reviewed.lawyer_review_status == "corrected"
    assert reviewed.lawyer_notes == "Lawyer correction must be preserved."
