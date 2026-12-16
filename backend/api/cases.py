
from datetime import datetime, timezone
import logging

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
from models.document import Document
from services.case_analysis import analyze_case_text, CaseAnalysisError
from services.persistent_case_analysis import analyze_documents_with_cache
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
