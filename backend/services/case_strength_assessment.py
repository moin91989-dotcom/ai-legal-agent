from sqlalchemy.orm import Session

from models.case_fact import CaseFact
from models.case_claim import CaseClaim
from models.case_event import CaseEvent
from models.legal_issue import LegalIssue
from models.legal_authority import LegalAuthority
from models.case_contradiction import CaseContradiction
from models.precedent import Precedent
from models.judgment import Judgment


def _has_traceable_source(record):
    return bool(
        record.source_document_id
        and (record.source_snippet or "").strip()
        and record.page_number is not None
    )


def _confidence(record):
    value = record.extraction_confidence
    return float(value) if value is not None else None


def build_case_strength_assessment(
    db: Session,
    case_id: int,
    analysis_run_id: int,
) -> dict:
    """
    Build a deterministic, read-only case strength and risk assessment.

    Case facts, claims, events and issues are restricted to the supplied
    completed case-understanding run. Authorities and precedents are
    case-wide records because those models do not carry that run ID.

    This function does not call an AI model and does not write to the DB.
    """

    facts = (
        db.query(CaseFact)
        .filter(
            CaseFact.case_id == case_id,
            CaseFact.ai_analysis_run_id == analysis_run_id,
        )
        .order_by(CaseFact.id.asc())
        .all()
    )

    claims = (
        db.query(CaseClaim)
        .filter(
            CaseClaim.case_id == case_id,
            CaseClaim.ai_analysis_run_id == analysis_run_id,
        )
        .order_by(CaseClaim.id.asc())
        .all()
    )

    events = (
        db.query(CaseEvent)
        .filter(
            CaseEvent.case_id == case_id,
            CaseEvent.ai_analysis_run_id == analysis_run_id,
        )
        .order_by(CaseEvent.id.asc())
        .all()
    )

    issues = (
        db.query(LegalIssue)
        .filter(
            LegalIssue.case_id == case_id,
            LegalIssue.ai_analysis_run_id == analysis_run_id,
        )
        .order_by(LegalIssue.id.asc())
        .all()
    )

    authorities = (
        db.query(LegalAuthority)
        .filter(LegalAuthority.case_id == case_id)
        .order_by(LegalAuthority.id.asc())
        .all()
    )

    contradictions = (
        db.query(CaseContradiction)
        .filter(
            CaseContradiction.case_id == case_id,
            CaseContradiction.ai_analysis_run_id == analysis_run_id,
        )
        .order_by(CaseContradiction.id.asc())
        .all()
    )

    precedent_rows = (
        db.query(Precedent, Judgment)
        .join(Judgment, Precedent.judgment_id == Judgment.id)
        .filter(Precedent.case_id == case_id)
        .order_by(Precedent.id.asc())
        .all()
    )

    traceable_facts = [
        item for item in facts if _has_traceable_source(item)
    ]
    weak_facts = [
        item for item in facts
        if not _has_traceable_source(item)
        or (_confidence(item) is not None and _confidence(item) < 0.5)
    ]

    supporting = []
    adverse = []
    distinguishable = []
    pending = []
    rejected = []
    reviewed = []

    for precedent, judgment in precedent_rows:
        status = (precedent.lawyer_review_status or "pending").lower()
        classification = (precedent.classification or "").lower()

        item = {
            "precedent_id": precedent.id,
            "judgment_id": judgment.id,
            "judgment_title": judgment.title,
            "citation": judgment.citation,
            "court": judgment.court,
            "classification": classification,
            "review_status": status,
            "reasoning": precedent.reasoning,
            "confidence": precedent.confidence,
            "fact_similarity": precedent.fact_similarity,
            "issue_similarity": precedent.issue_similarity,
        }

        if status == "rejected":
            rejected.append(item)
        elif status in ("approved", "corrected"):
            reviewed.append(item)
            if classification == "supporting":
                supporting.append(item)
            elif classification == "adverse":
                adverse.append(item)
            elif classification == "distinguishable":
                distinguishable.append(item)
        else:
            pending.append(item)

    unresolved_contradictions = [
        item for item in contradictions
        if (item.review_status or "").lower() == "needs_review"
    ]

    other_contradictions = [
        item for item in contradictions
        if (item.review_status or "").lower() != "needs_review"
    ]

    verified_authorities = [
        item for item in authorities
        if (item.verification_status or "").lower() == "verified"
    ]
    unverified_authorities = [
        item for item in authorities
        if (item.verification_status or "").lower() != "verified"
    ]

    evidence_gaps = []

    if not facts:
        evidence_gaps.append({
            "type": "missing_facts",
            "detail": "No facts were saved for the latest case analysis.",
        })

    if weak_facts:
        evidence_gaps.append({
            "type": "fact_source_traceability",
            "detail": (
                f"{len(weak_facts)} fact record(s) have missing source "
                "traceability or low extraction confidence. Check the "
                "original documents."
            ),
        })

    if not claims:
        evidence_gaps.append({
            "type": "missing_claims",
            "detail": "No claims or defences were identified in this analysis.",
        })

    if not issues:
        evidence_gaps.append({
            "type": "missing_legal_issues",
            "detail": "No legal issues were saved for this analysis run.",
        })

    if not authorities:
        evidence_gaps.append({
            "type": "missing_authorities",
            "detail": "No case-wide legal authority records were found.",
        })
    elif unverified_authorities:
        evidence_gaps.append({
            "type": "authority_verification",
            "detail": (
                f"{len(unverified_authorities)} case-wide authority "
                "record(s) are not marked verified."
            ),
        })

    if pending:
        evidence_gaps.append({
            "type": "precedent_lawyer_review",
            "detail": (
                f"{len(pending)} precedent record(s) are awaiting lawyer "
                "review and are not counted as supporting or adverse."
            ),
        })

    if unresolved_contradictions:
        evidence_gaps.append({
            "type": "unresolved_discrepancies",
            "detail": (
                f"{len(unresolved_contradictions)} possible discrepancy "
                "record(s) still need review. They are not treated as "
                "confirmed contradictions."
            ),
        })

    if not facts or not issues:
        rating = "Insufficient evidence"
        rating_reason = (
            "The latest analysis does not contain enough saved facts "
            "or legal issues for a meaningful preliminary assessment."
        )
    elif not traceable_facts:
        rating = "Needs review"
        rating_reason = (
            "The saved facts lack sufficient source traceability. "
            "Verify the underlying documents before assessing strength."
        )
    elif adverse and len(adverse) >= len(supporting):
        rating = "Mixed / contested"
        rating_reason = (
            "Lawyer-reviewed adverse precedents are at least as numerous "
            "as lawyer-reviewed supporting precedents."
        )
    elif (
        len(traceable_facts) >= 3
        and len(supporting) > len(adverse)
        and not unresolved_contradictions
    ):
        rating = "Better supported"
        rating_reason = (
            "Several facts have traceable sources and reviewed supporting "
            "precedents outnumber reviewed adverse precedents. This is "
            "not a prediction of the case outcome."
        )
    else:
        rating = "Needs review"
        rating_reason = (
            "Some supporting material exists, but the available evidence, "
            "legal research or review status does not justify a stronger "
            "preliminary assessment."
        )

    risks = []

    if adverse:
        risks.append({
            "type": "adverse_precedents",
            "count": len(adverse),
            "detail": "Lawyer-reviewed adverse precedents require legal analysis.",
        })

    if unresolved_contradictions:
        risks.append({
            "type": "possible_discrepancies",
            "count": len(unresolved_contradictions),
            "detail": "Possible discrepancies require verification against original sources.",
        })

    if weak_facts:
        risks.append({
            "type": "weak_fact_traceability",
            "count": len(weak_facts),
            "detail": "Some fact records have incomplete provenance or low extraction confidence.",
        })

    if unverified_authorities:
        risks.append({
            "type": "unverified_authorities",
            "count": len(unverified_authorities),
            "detail": "Authority records not marked verified should be checked against authoritative sources.",
        })

    return {
        "case_id": case_id,
        "analysis_run_id": analysis_run_id,
        "assessment_type": "deterministic_preliminary_assessment",
        "overall_rating": rating,
        "overall_reason": rating_reason,
        "counts": {
            "facts": len(facts),
            "traceable_facts": len(traceable_facts),
            "facts_needing_source_review": len(weak_facts),
            "claims_and_defences": len(claims),
            "events": len(events),
            "legal_issues": len(issues),
            "case_wide_authorities": len(authorities),
            "verified_authorities": len(verified_authorities),
            "authorities_needing_verification": len(unverified_authorities),
            "reviewed_precedents": len(reviewed),
            "supporting_precedents": len(supporting),
            "adverse_precedents": len(adverse),
            "distinguishable_precedents": len(distinguishable),
            "pending_precedents": len(pending),
            "rejected_precedents_excluded": len(rejected),
            "possible_discrepancies_needing_review": len(unresolved_contradictions),
        },
        "strengths": [
            {
                "type": "traceable_facts",
                "count": len(traceable_facts),
                "detail": "Fact records with a linked source document, snippet and page number.",
            },
            {
                "type": "reviewed_supporting_precedents",
                "count": len(supporting),
                "detail": "Only lawyer-approved or lawyer-corrected supporting precedents.",
            },
        ],
        "weaknesses": (
            [
                {
                    "type": "reviewed_adverse_precedents",
                    "count": len(adverse),
                    "detail": "Lawyer-reviewed adverse precedents require legal analysis.",
                }
            ]
            if adverse
            else []
        ),
        "evidence_gaps": evidence_gaps,
        "risks": risks,
        "legal_issues": [
            {
                "id": item.id,
                "title": item.title,
                "question": item.issue_question,
                "priority": item.priority,
                "status": item.status,
            }
            for item in issues
        ],
        "precedent_review": {
            "supporting": supporting,
            "adverse": adverse,
            "distinguishable": distinguishable,
            "pending": pending,
            "rejected_excluded": rejected,
        },
        "contradiction_review": {
            "needs_review": [
                {
                    "id": item.id,
                    "conflict_type": item.conflict_type,
                    "severity": item.severity,
                    "explanation": item.explanation,
                    "review_status": item.review_status,
                }
                for item in unresolved_contradictions
            ],
            "other_review_statuses_count": len(other_contradictions),
        },
        "scope_notes": [
            "Facts, claims, events and legal issues are limited to the latest completed case-understanding run.",
            "Authorities and precedents are case-wide records and may originate from different research runs.",
            "Claims and defences are allegations, not established facts.",
            "Extraction confidence is not proof that a fact is true.",
            "Precedent similarity and confidence scores are estimates, not verified legal measurements.",
            "Rejected precedents are excluded; pending precedents are not counted as supporting or adverse.",
            "This assessment is decision-support only and requires review by a qualified lawyer.",
        ],
    }