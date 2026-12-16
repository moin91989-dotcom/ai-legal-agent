from sqlalchemy.exc import IntegrityError

from models.precedent import Precedent
from services.legal_research.precedent_classification import (
    classify_precedent,
)


MIN_PRECEDENT_CONFIDENCE = 0.55


def classify_and_persist_precedent(
    db,
    case_id,
    legal_issue_id,
    judgment_id,
    case_context,
    issue_context,
    judgment_metadata,
    judgment_analysis,
):
    existing = (
        db.query(Precedent)
        .filter(
            Precedent.case_id == case_id,
            Precedent.legal_issue_id == legal_issue_id,
            Precedent.judgment_id == judgment_id,
        )
        .first()
    )

    if existing is not None:
        return {
            "success": True,
            "created": False,
            "reason": "duplicate",
            "precedent_id": existing.id,
        }

    classification = classify_precedent(
        case_context=case_context,
        issue_context=issue_context,
        judgment_metadata=judgment_metadata,
        judgment_analysis=judgment_analysis,
    )

    if classification["confidence"] < MIN_PRECEDENT_CONFIDENCE:
        return {
            "success": True,
            "created": False,
            "reason": "low_confidence",
            "confidence": classification["confidence"],
        }

    precedent = Precedent(
        case_id=case_id,
        legal_issue_id=legal_issue_id,
        judgment_id=judgment_id,
        classification=classification["classification"],
        reasoning=classification["reasoning"],
        fact_similarity=classification["fact_similarity"],
        issue_similarity=classification["issue_similarity"],
        confidence=classification["confidence"],
        authority_level=None,
        lawyer_review_status="pending",
    )

    db.add(precedent)

    try:
        db.commit()
    except IntegrityError:
        db.rollback()

        existing = (
            db.query(Precedent)
            .filter(
                Precedent.case_id == case_id,
                Precedent.legal_issue_id == legal_issue_id,
                Precedent.judgment_id == judgment_id,
            )
            .first()
        )

        if existing is not None:
            return {
                "success": True,
                "created": False,
                "reason": "duplicate",
                "precedent_id": existing.id,
            }

        raise

    db.refresh(precedent)

    return {
        "success": True,
        "created": True,
        "reason": "created",
        "precedent_id": precedent.id,
        "confidence": classification["confidence"],
    }
