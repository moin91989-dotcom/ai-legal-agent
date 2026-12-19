from sqlalchemy.orm import Session

from models.case_fact import CaseFact
from models.case_claim import CaseClaim
from models.case_event import CaseEvent
from models.legal_issue import LegalIssue
from models.legal_authority import LegalAuthority
from models.case_contradiction import CaseContradiction
from models.precedent import Precedent
from models.judgment import Judgment


def _source_status(record):
    if (
        record.source_document_id
        and (record.source_snippet or "").strip()
        and record.page_number is not None
    ):
        return "traceable"
    return "source_review_required"


def _precedent_item(precedent, judgment):
    return {
        "precedent_id": precedent.id,
        "judgment_id": judgment.id,
        "title": judgment.title,
        "citation": judgment.citation,
        "court": judgment.court,
        "classification": precedent.classification,
        "reasoning": precedent.reasoning,
        "lawyer_review_status": precedent.lawyer_review_status,
    }


def build_lawyer_preparation(
    db: Session,
    case_id: int,
    analysis_run_id: int,
) -> dict:
    """
    Build a deterministic, read-only hearing preparation brief.
    All suggestions are grounded in saved case records.
    No AI model calls and no database writes.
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
        .order_by(CaseEvent.event_order.asc(), CaseEvent.id.asc())
        .all()
    )

    issues = (
        db.query(LegalIssue)
        .filter(
            LegalIssue.case_id == case_id,
            LegalIssue.ai_analysis_run_id == analysis_run_id,
        )
        .order_by(LegalIssue.priority.asc(), LegalIssue.id.asc())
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
        item for item in facts if _source_status(item) == "traceable"
    ]
    facts_needing_review = [
        item for item in facts if _source_status(item) != "traceable"
    ]

    supporting_precedents = []
    adverse_precedents = []
    pending_precedents = []
    distinguishable_precedents = []

    for precedent, judgment in precedent_rows:
        status = (precedent.lawyer_review_status or "pending").lower()
        classification = (precedent.classification or "").lower()
        item = _precedent_item(precedent, judgment)

        if status not in ("approved", "corrected"):
            if status != "rejected":
                pending_precedents.append(item)
            continue

        if classification == "supporting":
            supporting_precedents.append(item)
        elif classification == "adverse":
            adverse_precedents.append(item)
        elif classification == "distinguishable":
            distinguishable_precedents.append(item)

    unresolved_discrepancies = [
        item for item in contradictions
        if (item.review_status or "").lower() == "needs_review"
    ]

    unverified_authorities = [
        item for item in authorities
        if (item.verification_status or "").lower() != "verified"
    ]

    issue_briefs = []
    questions_for_counsel = []

    for issue in issues:
        issue_briefs.append({
            "issue_id": issue.id,
            "title": issue.title,
            "question": issue.issue_question,
            "description": issue.description,
            "priority": issue.priority,
            "status": issue.status,
        })

        questions_for_counsel.append({
            "issue_id": issue.id,
            "question": (
                f"What facts and documents establish the position on: "
                f"{issue.issue_question or issue.title}?"
            ),
            "purpose": "Prepare a record-based response to this legal issue.",
        })

    claim_groups = []
    for claim in claims:
        claim_groups.append({
            "claim_id": claim.id,
            "claim": claim.claim_text,
            "claim_type": claim.claim_type,
            "raised_by_party_id": claim.raised_by_party_id,
            "source_status": _source_status(claim),
            "preparation_note": (
                "Verify this pleaded or alleged position against its "
                "original source before relying on it."
            ),
        })

    fact_briefs = [
        {
            "fact_id": item.id,
            "fact": item.fact_text,
            "source_status": _source_status(item),
            "page_number": item.page_number,
            "extraction_confidence": (
                float(item.extraction_confidence)
                if item.extraction_confidence is not None else None
            ),
        }
        for item in facts
    ]

    timeline = [
        {
            "event_id": item.id,
            "date": item.event_date.isoformat() if item.event_date else None,
            "description": item.event_description,
            "source_status": _source_status(item),
            "page_number": item.page_number,
        }
        for item in events
    ]

    evidence_checklist = []

    if facts_needing_review:
        evidence_checklist.append({
            "priority": "high",
            "task": (
                f"Review source documents for {len(facts_needing_review)} "
                "fact record(s) without complete source traceability."
            ),
        })

    if unverified_authorities:
        evidence_checklist.append({
            "priority": "high",
            "task": (
                f"Verify {len(unverified_authorities)} legal authority "
                "record(s) against authoritative legal sources."
            ),
        })

    if pending_precedents:
        evidence_checklist.append({
            "priority": "high",
            "task": (
                f"Have a lawyer review {len(pending_precedents)} pending "
                "precedent record(s) before relying on them."
            ),
        })

    if unresolved_discrepancies:
        evidence_checklist.append({
            "priority": "high",
            "task": (
                f"Resolve or explain {len(unresolved_discrepancies)} "
                "possible discrepancy record(s); these are not confirmed "
                "contradictions."
            ),
        })

    if not claims:
        evidence_checklist.append({
            "priority": "medium",
            "task": "Review pleadings and identify the parties' actual claims and defences.",
        })

    if not evidence_checklist:
        evidence_checklist.append({
            "priority": "medium",
            "task": "Conduct a final source-document and authority verification before hearing.",
        })

    oral_preparation = []
    for claim in claims:
        oral_preparation.append({
            "claim_id": claim.id,
            "position": claim.claim_text,
            "preparation": (
                "Prepare a concise submission supported by the original "
                "document, relevant page and applicable verified authority."
            ),
            "limitation": "This is a preparation prompt, not a generated legal argument.",
        })

    hearing_checklist = [
        "Confirm the latest pleadings and relief requested.",
        "Verify every relied-upon fact against its original document and page.",
        "Confirm the current text and applicability of each relied-upon legal provision.",
        "Review approved and corrected precedents and check their current legal status.",
        "Prepare responses to adverse material and unresolved discrepancies.",
        "Identify missing documents and obtain them where available.",
        "Confirm procedural requirements, filing status and hearing directions.",
    ]

    return {
        "case_id": case_id,
        "analysis_run_id": analysis_run_id,
        "preparation_type": "deterministic_lawyer_hearing_preparation",
        "summary": (
            "Preparation brief generated from saved case records. "
            "All claims remain allegations or pleaded positions unless "
            "independently established."
        ),
        "counts": {
            "facts": len(facts),
            "traceable_facts": len(traceable_facts),
            "facts_needing_source_review": len(facts_needing_review),
            "claims_and_defences": len(claims),
            "timeline_events": len(events),
            "legal_issues": len(issues),
            "case_wide_authorities": len(authorities),
            "authorities_needing_verification": len(unverified_authorities),
            "reviewed_supporting_precedents": len(supporting_precedents),
            "reviewed_adverse_precedents": len(adverse_precedents),
            "distinguishable_precedents": len(distinguishable_precedents),
            "pending_precedents": len(pending_precedents),
            "possible_discrepancies_needing_review": len(unresolved_discrepancies),
        },
        "legal_issues": issue_briefs,
        "facts_for_hearing": fact_briefs,
        "claims_and_defences": claim_groups,
        "chronology": timeline,
        "questions_for_counsel": questions_for_counsel,
        "oral_submission_preparation": oral_preparation,
        "precedent_review": {
            "supporting": supporting_precedents,
            "adverse": adverse_precedents,
            "distinguishable": distinguishable_precedents,
            "pending_lawyer_review": pending_precedents,
        },
        "evidence_and_verification_checklist": evidence_checklist,
        "possible_discrepancies": [
            {
                "id": item.id,
                "severity": item.severity,
                "explanation": item.explanation,
                "review_status": item.review_status,
            }
            for item in unresolved_discrepancies
        ],
        "hearing_checklist": hearing_checklist,
        "scope_notes": [
            "Facts, claims, events and legal issues are from the latest completed case analysis.",
            "Authorities and precedents are case-wide records, not necessarily from the latest research run.",
            "Only approved or corrected precedents are included in reviewed precedent categories.",
            "Pending precedents require lawyer review; rejected precedents are excluded.",
            "Extraction confidence is not proof that a fact is true.",
            "Possible discrepancies awaiting review are not confirmed contradictions.",
            "No court outcome, legal opinion or win probability is predicted.",
            "A qualified lawyer must verify the record and approve all hearing submissions.",
        ],
    }
