
from datetime import datetime, timezone
import logging

from fastapi.responses import Response
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from database import SessionLocal
from models.case import Case
from models.user import User
from utils.auth import get_current_user
from models.ai_analysis_run import AIAnalysisRun
from models.legal_issue import LegalIssue
from models.case_summary import CaseSummary
from models.case_party import CaseParty
from models.case_fact import CaseFact
from models.case_event import CaseEvent
from models.case_claim import CaseClaim
from models.case_contradiction import CaseContradiction
from models.document import Document
from services.case_analysis import analyze_case_text, CaseAnalysisError
from services.persistent_case_analysis import analyze_documents_with_cache
from services.contradiction_detection import detect_and_persist_contradictions
from services.case_strength_assessment import build_case_strength_assessment
from services.lawyer_preparation import build_lawyer_preparation
from services.legal_drafting import build_legal_draft
from services.final_case_report import build_final_case_report, render_final_report_pdf
from services.legal_research.issue_identification import identify_legal_issues

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/cases", tags=["Cases"])


def get_db():
    db = SessionLocal()

    try:
        yield db
    finally:
        db.close()


def get_source_document_id(
    source_document: str | None,
    documents: list[Document]
) -> int | None:
    """
    Match the AI-returned source filename to the actual Document row.

    Returns the Document.id when a matching filename is found.
    Returns None when the AI did not provide a source or the filename
    could not be matched safely.
    """

    if not source_document:
        return None

    source_name = source_document.strip().lower()

    for document in documents:
        if document.filename.strip().lower() == source_name:
            return document.id

    return None


@router.post("/")
def create_case(
    case_name: str,
    case_number: str | None = None,
    case_type: str | None = None,
    description: str | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    new_case = Case(
        user_id=current_user.id,
        case_name=case_name,
        case_number=case_number,
        case_type=case_type,
        description=description
    )

    db.add(new_case)
    db.commit()
    db.refresh(new_case)

    return {
        "message": "Case created successfully",
        "case_id": new_case.id,
        "case_name": new_case.case_name,
        "case_number": new_case.case_number,
        "case_type": new_case.case_type,
        "description": new_case.description,
        "user_id": new_case.user_id
    }


@router.get("/")
def get_my_cases(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    cases = (
        db.query(Case)
        .filter(
            Case.user_id == current_user.id,
            Case.is_deleted == False
        )
        .order_by(Case.created_at.desc())
        .all()
    )

    return [
        {
            "case_id": case.id,
            "case_name": case.case_name,
            "case_number": case.case_number,
            "case_type": case.case_type,
            "description": case.description,
            "status": case.status,
            "created_at": case.created_at,
            "updated_at": case.updated_at
        }
        for case in cases
    ]


@router.get("/{case_id}")
def get_case(
    case_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    case = (
        db.query(Case)
        .filter(
            Case.id == case_id,
            Case.user_id == current_user.id,
            Case.is_deleted == False
        )
        .first()
    )

    if not case:
        return {
            "detail": "Case not found"
        }

    return {
        "case_id": case.id,
        "case_name": case.case_name,
        "case_number": case.case_number,
        "case_type": case.case_type,
        "description": case.description,
        "status": case.status,
        "created_at": case.created_at,
        "updated_at": case.updated_at
    }


@router.post("/{case_id}/analyze")
def analyze_case(
    case_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    # Verify that the case belongs to the logged-in user
    case = (
        db.query(Case)
        .filter(
            Case.id == case_id,
            Case.user_id == current_user.id,
            Case.is_deleted == False
        )
        .first()
    )

    if not case:
        raise HTTPException(
            status_code=404,
            detail="Case not found"
        )

    # Get completed, non-deleted documents for this case
    documents = (
        db.query(Document)
        .filter(
            Document.case_id == case_id,
            Document.is_deleted == False,
            Document.processing_status == "completed"
        )
        .order_by(Document.id.asc())
        .all()
    )

    if not documents:
        raise HTTPException(
            status_code=400,
            detail="No completed documents found for this case"
        )

    # Combine extracted text from all completed documents.
    # The extracted text already contains real page markers such as:
    # --- page 1 ---
    # --- page 2 ---
    document_texts = []

    for document in documents:
        if document.extracted_text:
            document_texts.append(
                f"\n--- DOCUMENT: {document.filename} ---\n"
                f"{document.extracted_text}\n"
            )

    if not document_texts:
        raise HTTPException(
            status_code=400,
            detail="Completed documents contain no extracted text"
        )

    case_text = "\n".join(document_texts)

    # Create AI analysis run
    analysis_run = AIAnalysisRun(
        case_id=case_id,
        run_type="case_understanding",
        model_name="openai/gpt-oss-20b",
        status="running",
        started_at=datetime.now(timezone.utc)
    )

    db.add(analysis_run)
    db.commit()
    db.refresh(analysis_run)

    try:
        # Run AI analysis
        result = analyze_documents_with_cache(documents, db, analysis_run.id)

        # Identify legal issues without making Phase 1 analysis dependent
        # on the success of the separate issue-identification AI call.
        legal_issue_warning = None

        try:
            compact_issue_context = (
                f"CASE SUMMARY:\n{result.get('summary', '')}\n\n"
                f"PARTIES:\n{result.get('parties', [])}\n\n"
                f"KEY FACTS:\n{result.get('facts', [])}\n\n"
                f"EVENTS:\n{result.get('events', [])}\n\n"
                f"CLAIMS AND DEFENCES:\n{result.get('claims', [])}"
            )
            identified_issues = identify_legal_issues(compact_issue_context)
        except CaseAnalysisError as exc:
            identified_issues = []
            legal_issue_warning = str(exc)


        # ---------------------------------------------------------
        # SOURCE DOCUMENT MAPPING
        # ---------------------------------------------------------
        #
        # AI returns the original filename, for example:
        # "test case.pdf"
        #
        # We map that filename to the real documents.id so the
        # database stores an actual foreign-key relationship.
        # ---------------------------------------------------------

        # Save summary
        db.query(CaseSummary).filter(
            CaseSummary.case_id == case_id,
            CaseSummary.is_current == True
        ).update({
            "is_current": False
        })

        summary = CaseSummary(
            case_id=case_id,
            summary_text=result["summary"],
            is_current=True,
            ai_analysis_run_id=analysis_run.id
        )

        db.add(summary)

        # ---------------------------------------------------------
        # SAVE PARTIES
        # ---------------------------------------------------------

        for party in result["parties"]:
            source_document_id = get_source_document_id(
                party.get("source_document"),
                documents
            )

            db.add(
                CaseParty(
                    case_id=case_id,
                    name=party["name"],
                    role=party["role"],
                    description=party["description"],
                    source_document_id=source_document_id,
                    source_snippet=party["source_snippet"],
                    page_number=party["page_number"],
                    extraction_confidence=party["confidence"],
                    ai_analysis_run_id=analysis_run.id
                )
            )

        # ---------------------------------------------------------
        # SAVE FACTS
        # ---------------------------------------------------------

        for fact in result["facts"]:
            source_document_id = get_source_document_id(
                fact.get("source_document"),
                documents
            )

            db.add(
                CaseFact(
                    case_id=case_id,
                    fact_text=fact["fact_text"],
                    fact_type=fact["fact_type"],
                    source_document_id=source_document_id,
                    source_snippet=fact["source_snippet"],
                    page_number=fact["page_number"],
                    extraction_confidence=fact["confidence"],
                    ai_analysis_run_id=analysis_run.id
                )
            )

        # ---------------------------------------------------------
        # SAVE EVENTS
        # ---------------------------------------------------------

        for event in result["events"]:
            event_date = None

            if event["event_date"]:
                event_date = datetime.strptime(
                    event["event_date"],
                    "%Y-%m-%d"
                ).date()

            source_document_id = get_source_document_id(
                event.get("source_document"),
                documents
            )

            db.add(
                CaseEvent(
                    case_id=case_id,
                    event_date=event_date,
                    event_description=event["event_description"],
                    source_document_id=source_document_id,
                    source_snippet=event["source_snippet"],
                    page_number=event["page_number"],
                    extraction_confidence=event["confidence"],
                    ai_analysis_run_id=analysis_run.id
                )
            )

        # ---------------------------------------------------------
        # SAVE CLAIMS
        # ---------------------------------------------------------

        for claim in result["claims"]:
            source_document_id = get_source_document_id(
                claim.get("source_document"),
                documents
            )

            db.add(
                CaseClaim(
                    case_id=case_id,
                    claim_text=claim["claim_text"],
                    claim_type=claim["claim_type"],
                    source_document_id=source_document_id,
                    source_snippet=claim["source_snippet"],
                    page_number=claim["page_number"],
                    extraction_confidence=claim["confidence"],
                    ai_analysis_run_id=analysis_run.id
                )
            )

        # ---------------------------------------------------------
        # SAVE AI-IDENTIFIED LEGAL ISSUES
        # ---------------------------------------------------------

        for issue in identified_issues:
            db.add(
                LegalIssue(
                    case_id=case_id,
                    ai_analysis_run_id=analysis_run.id,
                    title=issue["title"],
                    issue_question=issue["issue_question"],
                    description=issue["description"],
                    category=issue["category"],
                    priority=issue["priority"],
                    confidence=issue["confidence"],
                    status="proposed"
                )
            )

        # Mark analysis as completed
        analysis_run.status = "completed"
        analysis_run.finished_at = datetime.now(timezone.utc)

        db.commit()

        return {
            "message": "Case analysis completed successfully",
            "case_id": case_id,
            "analysis_run_id": analysis_run.id,
            "result": result,
            "legal_issues": identified_issues,
            "legal_issue_identification_warning": legal_issue_warning
        }

    except CaseAnalysisError as exc:
        analysis_run.status = "failed"
        analysis_run.error_message = str(exc)
        analysis_run.finished_at = datetime.now(timezone.utc)

        db.commit()

        raise HTTPException(
            status_code=500,
            detail=str(exc)
        )

    except Exception:
        logger.exception(
            "Unexpected error during case analysis (case_id=%s)",
            case_id,
        )
        db.rollback()

        analysis_run.status = "failed"
        analysis_run.error_message = "Unexpected analysis error"
        analysis_run.finished_at = datetime.now(timezone.utc)

        db.commit()

        raise HTTPException(
            status_code=500,
            detail="Unexpected error during case analysis"
        )


@router.get("/{case_id}/analysis/latest")
def get_latest_case_analysis(
    case_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Restore the latest completed case-understanding analysis."""

    case = (
        db.query(Case)
        .filter(
            Case.id == case_id,
            Case.user_id == current_user.id,
            Case.is_deleted == False
        )
        .first()
    )

    if not case:
        raise HTTPException(status_code=404, detail="Case not found")

    analysis_run = (
        db.query(AIAnalysisRun)
        .filter(
            AIAnalysisRun.case_id == case_id,
            AIAnalysisRun.run_type == "case_understanding",
            AIAnalysisRun.status == "completed"
        )
        .order_by(AIAnalysisRun.id.desc())
        .first()
    )

    if not analysis_run:
        raise HTTPException(
            status_code=404,
            detail="No completed case analysis found"
        )

    summary = (
        db.query(CaseSummary)
        .filter(
            CaseSummary.case_id == case_id,
            CaseSummary.ai_analysis_run_id == analysis_run.id
        )
        .first()
    )

    if not summary:
        raise HTTPException(
            status_code=404,
            detail="No saved summary found for the latest analysis"
        )

    documents = (
        db.query(Document)
        .filter(
            Document.case_id == case_id,
            Document.is_deleted == False
        )
        .all()
    )
    document_names = {document.id: document.filename for document in documents}

    parties = (
        db.query(CaseParty)
        .filter(
            CaseParty.case_id == case_id,
            CaseParty.ai_analysis_run_id == analysis_run.id
        )
        .order_by(CaseParty.id.asc())
        .all()
    )

    facts = (
        db.query(CaseFact)
        .filter(
            CaseFact.case_id == case_id,
            CaseFact.ai_analysis_run_id == analysis_run.id
        )
        .order_by(CaseFact.id.asc())
        .all()
    )

    events = (
        db.query(CaseEvent)
        .filter(
            CaseEvent.case_id == case_id,
            CaseEvent.ai_analysis_run_id == analysis_run.id
        )
        .order_by(
            CaseEvent.event_date.asc().nullslast(),
            CaseEvent.id.asc()
        )
        .all()
    )

    claims = (
        db.query(CaseClaim)
        .filter(
            CaseClaim.case_id == case_id,
            CaseClaim.ai_analysis_run_id == analysis_run.id
        )
        .order_by(CaseClaim.id.asc())
        .all()
    )

    def source_filename(document_id):
        return document_names.get(document_id) if document_id else None

    return {
        "case_id": case_id,
        "analysis_run_id": analysis_run.id,
        "generated_at": (
            summary.generated_at.isoformat()
            if summary.generated_at else None
        ),
        "result": {
            "summary": summary.summary_text,
            "parties": [
                {
                    "name": item.name,
                    "role": item.role,
                    "description": item.description,
                    "source_document": source_filename(item.source_document_id),
                    "source_snippet": item.source_snippet,
                    "page_number": item.page_number,
                    "confidence": item.extraction_confidence
                }
                for item in parties
            ],
            "facts": [
                {
                    "fact_text": item.fact_text,
                    "fact_type": item.fact_type,
                    "source_document": source_filename(item.source_document_id),
                    "source_snippet": item.source_snippet,
                    "page_number": item.page_number,
                    "confidence": item.extraction_confidence
                }
                for item in facts
            ],
            "events": [
                {
                    "event_date": (
                        item.event_date.isoformat()
                        if item.event_date else None
                    ),
                    "event_description": item.event_description,
                    "source_document": source_filename(item.source_document_id),
                    "source_snippet": item.source_snippet,
                    "page_number": item.page_number,
                    "confidence": item.extraction_confidence
                }
                for item in events
            ],
            "claims": [
                {
                    "claim_text": item.claim_text,
                    "claim_type": item.claim_type,
                    "source_document": source_filename(item.source_document_id),
                    "source_snippet": item.source_snippet,
                    "page_number": item.page_number,
                    "confidence": item.extraction_confidence
                }
                for item in claims
            ]
        }
    }

@router.get("/{case_id}/timeline")
def get_case_timeline(
    case_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Return the latest saved case timeline with source references."""

    case = (
        db.query(Case)
        .filter(
            Case.id == case_id,
            Case.user_id == current_user.id,
            Case.is_deleted == False
        )
        .first()
    )

    if not case:
        raise HTTPException(status_code=404, detail="Case not found")

    analysis_run = (
        db.query(AIAnalysisRun)
        .filter(
            AIAnalysisRun.case_id == case_id,
            AIAnalysisRun.run_type == "case_understanding",
            AIAnalysisRun.status == "completed"
        )
        .order_by(AIAnalysisRun.id.desc())
        .first()
    )

    if not analysis_run:
        raise HTTPException(
            status_code=404,
            detail="No completed case analysis found"
        )

    events = (
        db.query(CaseEvent)
        .filter(
            CaseEvent.case_id == case_id,
            CaseEvent.ai_analysis_run_id == analysis_run.id
        )
        .order_by(
            CaseEvent.event_date.asc().nullslast(),
            CaseEvent.event_order.asc().nullslast(),
            CaseEvent.id.asc()
        )
        .all()
    )

    documents = (
        db.query(Document)
        .filter(
            Document.case_id == case_id,
            Document.is_deleted == False
        )
        .all()
    )
    document_names = {
        document.id: document.filename
        for document in documents
    }

    def serialize_event(item):
        return {
            "id": item.id,
            "event_date": (
                item.event_date.isoformat()
                if item.event_date else None
            ),
            "event_order": item.event_order,
            "event_description": item.event_description,
            "source_document": document_names.get(
                item.source_document_id
            ),
            "page_number": item.page_number,
            "source_snippet": item.source_snippet,
            "confidence": item.extraction_confidence
        }

    dated_events = [
        serialize_event(item)
        for item in events
        if item.event_date is not None
    ]

    undated_events = [
        serialize_event(item)
        for item in events
        if item.event_date is None
    ]

    return {
        "case_id": case_id,
        "analysis_run_id": analysis_run.id,
        "total_events": len(events),
        "dated_events": dated_events,
        "undated_events": undated_events
    }


def _get_latest_completed_case_run(db, case_id):
    return (
        db.query(AIAnalysisRun)
        .filter(
            AIAnalysisRun.case_id == case_id,
            AIAnalysisRun.run_type == "case_understanding",
            AIAnalysisRun.status == "completed",
        )
        .order_by(AIAnalysisRun.id.desc())
        .first()
    )


def _serialize_contradiction(item):
    return {
        "id": item.id,
        "case_id": item.case_id,
        "analysis_run_id": item.ai_analysis_run_id,
        "conflict_type": item.conflict_type,
        "source_a": {
            "type": item.source_a_type,
            "record_id": item.source_a_record_id,
            "text": item.source_a_text,
            "document_id": item.source_a_document_id,
            "document_name": item.source_a_document_name,
            "page_number": item.source_a_page_number,
            "snippet": item.source_a_snippet,
        },
        "source_b": {
            "type": item.source_b_type,
            "record_id": item.source_b_record_id,
            "text": item.source_b_text,
            "document_id": item.source_b_document_id,
            "document_name": item.source_b_document_name,
            "page_number": item.source_b_page_number,
            "snippet": item.source_b_snippet,
        },
        "explanation": item.explanation,
        "confidence": item.confidence,
        "severity": item.severity,
        "review_status": item.review_status,
        "review_note": item.review_note,
        "reviewed_at": (
            item.reviewed_at.isoformat()
            if item.reviewed_at else None
        ),
        "created_at": (
            item.created_at.isoformat()
            if item.created_at else None
        ),
    }


def _get_owned_case_or_404(db, case_id, current_user):
    case = (
        db.query(Case)
        .filter(
            Case.id == case_id,
            Case.user_id == current_user.id,
            Case.is_deleted == False,
        )
        .first()
    )

    if not case:
        raise HTTPException(status_code=404, detail="Case not found")

    return case


@router.post("/{case_id}/contradictions/detect")
def detect_case_contradictions(
    case_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Detect and persist conservative discrepancies for the latest analysis."""

    _get_owned_case_or_404(db, case_id, current_user)

    analysis_run = _get_latest_completed_case_run(db, case_id)

    if not analysis_run:
        raise HTTPException(
            status_code=404,
            detail="No completed case analysis found",
        )

    try:
        detected = detect_and_persist_contradictions(
            db,
            case_id,
            analysis_run.id,
        )
        db.commit()
    except Exception:
        db.rollback()
        logger.exception(
            "Contradiction detection failed for case %s",
            case_id,
        )
        raise HTTPException(
            status_code=500,
            detail="Contradiction detection failed",
        )

    records = (
        db.query(CaseContradiction)
        .filter(
            CaseContradiction.case_id == case_id,
            CaseContradiction.ai_analysis_run_id == analysis_run.id,
        )
        .order_by(CaseContradiction.id.asc())
        .all()
    )

    return {
        "case_id": case_id,
        "analysis_run_id": analysis_run.id,
        "newly_detected": len(detected),
        "total_contradictions": len(records),
        "contradictions": [
            _serialize_contradiction(item)
            for item in records
        ],
    }


@router.get("/{case_id}/contradictions")
def get_case_contradictions(
    case_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """List saved contradictions for the latest completed analysis."""

    _get_owned_case_or_404(db, case_id, current_user)

    analysis_run = _get_latest_completed_case_run(db, case_id)

    if not analysis_run:
        raise HTTPException(
            status_code=404,
            detail="No completed case analysis found",
        )

    records = (
        db.query(CaseContradiction)
        .filter(
            CaseContradiction.case_id == case_id,
            CaseContradiction.ai_analysis_run_id == analysis_run.id,
        )
        .order_by(CaseContradiction.id.asc())
        .all()
    )

    return {
        "case_id": case_id,
        "analysis_run_id": analysis_run.id,
        "total_contradictions": len(records),
        "contradictions": [
            _serialize_contradiction(item)
            for item in records
        ],
    }


@router.get("/{case_id}/strength-assessment")
def get_case_strength_assessment(
    case_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Return a read-only strength and risk assessment for the latest analysis."""

    _get_owned_case_or_404(db, case_id, current_user)

    analysis_run = _get_latest_completed_case_run(db, case_id)

    if not analysis_run:
        raise HTTPException(
            status_code=404,
            detail="No completed case analysis found",
        )

    try:
        return build_case_strength_assessment(
            db,
            case_id,
            analysis_run.id,
        )
    except Exception:
        logger.exception(
            "Case strength assessment failed for case_id=%s",
            case_id,
        )
        raise HTTPException(
            status_code=500,
            detail="Unable to build case strength assessment",
        )

@router.get("/{case_id}/lawyer-preparation")
def get_lawyer_preparation(
    case_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Return a read-only hearing preparation brief for the latest analysis."""

    _get_owned_case_or_404(db, case_id, current_user)

    analysis_run = _get_latest_completed_case_run(db, case_id)

    if not analysis_run:
        raise HTTPException(
            status_code=404,
            detail="No completed case analysis found",
        )

    try:
        return build_lawyer_preparation(
            db,
            case_id,
            analysis_run.id,
        )
    except Exception:
        logger.exception(
            "Lawyer preparation failed for case_id=%s",
            case_id,
        )
        raise HTTPException(
            status_code=500,
            detail="Unable to build lawyer preparation brief",
        )

@router.get("/{case_id}/legal-draft")
def get_legal_draft(
    case_id: int,
    draft_type: str = "constitutional_petition",
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Generate an editable, read-only legal draft from saved case records."""

    _get_owned_case_or_404(db, case_id, current_user)

    analysis_run = _get_latest_completed_case_run(db, case_id)

    if not analysis_run:
        raise HTTPException(
            status_code=404,
            detail="No completed case analysis found",
        )

    try:
        return build_legal_draft(
            db,
            case_id,
            analysis_run.id,
            draft_type,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception:
        logger.exception("Legal draft generation failed for case_id=%s", case_id)
        raise HTTPException(
            status_code=500,
            detail="Unable to generate legal draft",
        )


@router.get("/{case_id}/final-report")
def get_final_case_report(
    case_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Build a read-only final case preparation report."""
    _get_owned_case_or_404(db, case_id, current_user)
    analysis_run = _get_latest_completed_case_run(db, case_id)
    if not analysis_run:
        raise HTTPException(status_code=404, detail="No completed case analysis found")
    try:
        return build_final_case_report(db, case_id, analysis_run.id)
    except Exception:
        logger.exception("Final case report failed for case_id=%s", case_id)
        raise HTTPException(status_code=500, detail="Unable to build final case report")


@router.get("/{case_id}/final-report/pdf")
def download_final_case_report_pdf(
    case_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Download the final case preparation report as a PDF."""
    _get_owned_case_or_404(db, case_id, current_user)
    analysis_run = _get_latest_completed_case_run(db, case_id)
    if not analysis_run:
        raise HTTPException(status_code=404, detail="No completed case analysis found")
    try:
        report = build_final_case_report(db, case_id, analysis_run.id)
        content = render_final_report_pdf(report)
        return Response(
            content=content,
            media_type="application/pdf",
            headers={
                "Content-Disposition": f'attachment; filename="case-{case_id}-final-report.pdf"'
            },
        )
    except Exception:
        logger.exception("Final case report PDF failed for case_id=%s", case_id)
        raise HTTPException(status_code=500, detail="Unable to generate final case report PDF")
