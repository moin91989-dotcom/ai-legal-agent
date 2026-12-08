from datetime import datetime, timezone
import json

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from database import SessionLocal
from models.case import Case
from models.judgment import Judgment
from models.research_query import ResearchQuery
from models.research_source import ResearchSource
from models.precedent import Precedent
from models.legal_authority import LegalAuthority
from models.legal_issue import LegalIssue
from models.judgment_analysis import JudgmentAnalysis
from models.research_run import ResearchRun
from models.user import User
from schemas.judgment import JudgmentResponse
from schemas.legal_research import (
    LegalResearchCreate,
    LegalResearchStatusResponse,
    LegalResearchReportResponse,
)
from services.legal_research.research_executor import (
    execute_legal_research,
)
from utils.auth import get_current_user
from services.case_analysis import CaseAnalysisError
from services.legal_research.judgment_analysis import analyze_judgment as run_judgment_analysis
from services.legal_research import pakistan_case_law_mcp as case_law_mcp
from services.legal_research import fsc_judgments


router = APIRouter(tags=["Legal Research"])


def get_db():
    db = SessionLocal()

    try:
        yield db
    finally:
        db.close()


@router.post(
    "/cases/{case_id}/legal-research",
    response_model=LegalResearchStatusResponse,
    status_code=201,
)
def start_legal_research(
    case_id: int,
    request: LegalResearchCreate,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    case = (
        db.query(Case)
        .filter(
            Case.id == case_id,
            Case.user_id == current_user.id,
            Case.is_deleted.is_(False),
        )
        .first()
    )

    if not case:
        raise HTTPException(
            status_code=404,
            detail="Case not found",
        )

    research_run = ResearchRun(
        case_id=case.id,
        user_id=current_user.id,
        status="queued",
        progress=0,
        current_stage="queued",
        research_config=(
            json.dumps(request.research_config)
            if request.research_config is not None
            else None
        ),
    )

    db.add(research_run)
    db.commit()
    db.refresh(research_run)

    background_tasks.add_task(
        execute_legal_research,
        research_run.id,
    )

    return research_run


@router.get(
    "/legal-research/{research_run_id}/status",
    response_model=LegalResearchStatusResponse,
)
def get_legal_research_status(
    research_run_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    research_run = (
        db.query(ResearchRun)
        .filter(
            ResearchRun.id == research_run_id,
            ResearchRun.user_id == current_user.id,
        )
        .first()
    )

    if not research_run:
        raise HTTPException(
            status_code=404,
            detail="Research run not found",
        )

    return research_run


@router.get(
    "/cases/{case_id}/legal-research/latest",
    response_model=LegalResearchStatusResponse,
)
def get_latest_legal_research(
    case_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    case = (
        db.query(Case)
        .filter(
            Case.id == case_id,
            Case.user_id == current_user.id,
            Case.is_deleted.is_(False),
        )
        .first()
    )

    if not case:
        raise HTTPException(status_code=404, detail="Case not found")

    research_run = (
        db.query(ResearchRun)
        .filter(
            ResearchRun.case_id == case_id,
            ResearchRun.user_id == current_user.id,
        )
        .order_by(ResearchRun.created_at.desc(), ResearchRun.id.desc())
        .first()
    )

    if not research_run:
        raise HTTPException(
            status_code=404,
            detail="No research run found for this case",
        )

    return research_run


@router.get(
    "/judgments/search",
    response_model=list[JudgmentResponse],
)
def search_judgments(
    q: str | None = Query(default=None, max_length=200),
    court: str | None = Query(default=None, max_length=255),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    query = db.query(Judgment)

    if q and q.strip():
        search_term = f"%{q.strip()}%"
        query = query.filter(
            Judgment.title.ilike(search_term)
            | Judgment.case_number.ilike(search_term)
            | Judgment.citation.ilike(search_term)
            | Judgment.judgment_text.ilike(search_term)
        )

    if court and court.strip():
        query = query.filter(
            Judgment.court.ilike(f"%{court.strip()}%")
        )

    return (
        query.order_by(Judgment.id.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )



@router.post("/judgments/{judgment_id}/analyze")
def analyze_stored_judgment(
    judgment_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    judgment = (
        db.query(Judgment)
        .filter(Judgment.id == judgment_id)
        .first()
    )

    if judgment is None:
        raise HTTPException(
            status_code=404,
            detail="Judgment not found",
        )

    if not judgment.judgment_text:
        raise HTTPException(
            status_code=422,
            detail="Judgment text is not available for analysis.",
        )

    try:
        analysis = run_judgment_analysis(
            judgment_text=judgment.judgment_text,
            court=judgment.court,
            title=judgment.title,
            citation=judgment.citation or "",
        )

        record = JudgmentAnalysis(
            judgment_id=judgment.id,
            summary=analysis["summary"],
            legal_issues=analysis["legal_issues"],
            parties_arguments=analysis["parties_arguments"],
            court_reasoning=analysis["court_reasoning"],
            holding=analysis["holding"],
            legal_principles=analysis["legal_principles"],
            relevant_paragraphs=analysis["relevant_paragraphs"],
            analysis_status="completed",
        )

        db.add(record)
        db.commit()
        db.refresh(record)

        def decode_value(value):
            try:
                return json.loads(value) if value else []
            except (ValueError, TypeError):
                return value or ""

        return {
            "id": record.id,
            "judgment_id": judgment.id,
            "title": judgment.title,
            "court": judgment.court,
            "citation": judgment.citation,
            "summary": record.summary,
            "legal_issues": decode_value(record.legal_issues),
            "parties_arguments": decode_value(record.parties_arguments),
            "court_reasoning": record.court_reasoning,
            "holding": record.holding,
            "legal_principles": decode_value(record.legal_principles),
            "relevant_paragraphs": decode_value(
                record.relevant_paragraphs
            ),
            "analysis_status": record.analysis_status,
            "created_at": record.created_at,
        }

    except CaseAnalysisError as exc:
        db.rollback()
        raise HTTPException(
            status_code=502,
            detail=f"Judgment analysis failed: {str(exc)}",
        ) from exc

    except Exception:
        db.rollback()
        raise


# Pakistan Case Law MCP endpoints
# Third-party research results; verify citations against official reports.


def _run_caselaw_provider(function, **kwargs):
    try:
        return function(**kwargs)
    except case_law_mcp.PakistanCaseLawMCPError as exc:
        raise HTTPException(
            status_code=502,
            detail=f"External Pakistan Case Law provider error: {str(exc)[:1000]}",
        ) from exc


@router.get("/caselaw/search")
def search_external_caselaw(
    q: str | None = Query(None, min_length=2, max_length=200),
    court: str | None = Query(None, max_length=100),
    judge: str | None = Query(None, max_length=100),
    author: str | None = Query(None, max_length=100),
    year_from: int | None = Query(None, ge=1900, le=2100),
    year_to: int | None = Query(None, ge=1900, le=2100),
    limit: int = Query(20, ge=1, le=50),
    offset: int = Query(0, ge=0),
    sort: str = Query("relevance"),
    current_user: User = Depends(get_current_user),
):
    if sort not in {"relevance", "newest", "court", "recently_added"}:
        raise HTTPException(status_code=422, detail="Invalid sort option.")
    if year_from and year_to and year_from > year_to:
        raise HTTPException(status_code=422, detail="year_from cannot exceed year_to.")
    return _run_caselaw_provider(
        case_law_mcp.search_cases,
        query=q, court=court, judge=judge, author=author,
        year_from=year_from, year_to=year_to,
        limit=limit, offset=offset, sort=sort,
    )


@router.get("/caselaw/search-questions")
def search_external_legal_questions(
    q: str = Query(..., min_length=2, max_length=200),
    court: str | None = Query(None, max_length=100),
    judge: str | None = Query(None, max_length=100),
    year_from: int | None = Query(None, ge=1900, le=2100),
    year_to: int | None = Query(None, ge=1900, le=2100),
    limit: int = Query(20, ge=1, le=50),
    offset: int = Query(0, ge=0),
    current_user: User = Depends(get_current_user),
):
    if year_from and year_to and year_from > year_to:
        raise HTTPException(status_code=422, detail="year_from cannot exceed year_to.")
    return _run_caselaw_provider(
        case_law_mcp.search_legal_questions,
        query=q, court=court, judge=judge,
        year_from=year_from, year_to=year_to,
        limit=limit, offset=offset,
    )


@router.get("/caselaw/citations/lookup")
def lookup_external_citation(
    journal: str = Query(..., min_length=1, max_length=120),
    year: int | None = Query(None, ge=1900, le=2100),
    page: int | None = Query(None, ge=1),
    limit: int = Query(20, ge=1, le=50),
    offset: int = Query(0, ge=0),
    current_user: User = Depends(get_current_user),
):
    return _run_caselaw_provider(
        case_law_mcp.lookup_citation,
        journal=journal, year=year, page=page,
        limit=limit, offset=offset,
    )


@router.get("/caselaw/cases/{case_id}")
def get_external_case(
    case_id: int,
    section: str = Query("summary"),
    paras: str | None = Query(None),
    find: str | None = Query(None, max_length=500),
    start: int | None = Query(None, ge=0),
    current_user: User = Depends(get_current_user),
):
    if section not in {"summary", "full", "outline"}:
        raise HTTPException(status_code=422, detail="Invalid case section.")
    return _run_caselaw_provider(
        case_law_mcp.get_case,
        case_id=case_id, section=section,
        paras=paras, find=find, start=start,
    )


@router.get("/caselaw/cases/{case_id}/citations")
def get_external_case_citations(
    case_id: int,
    limit: int = Query(20, ge=1, le=50),
    offset: int = Query(0, ge=0),
    current_user: User = Depends(get_current_user),
):
    return _run_caselaw_provider(
        case_law_mcp.get_case_citations,
        case_id=case_id, limit=limit, offset=offset,
    )


@router.get("/caselaw/cases/{case_id}/cited-by")
def get_external_cases_citing(
    case_id: int,
    limit: int = Query(20, ge=1, le=50),
    offset: int = Query(0, ge=0),
    current_user: User = Depends(get_current_user),
):
    return _run_caselaw_provider(
        case_law_mcp.get_cases_citing,
        case_id=case_id, limit=limit, offset=offset,
    )


@router.get("/caselaw/most-cited")
def get_external_most_cited_cases(
    limit: int = Query(20, ge=1, le=50),
    offset: int = Query(0, ge=0),
    current_user: User = Depends(get_current_user),
):
    return _run_caselaw_provider(
        case_law_mcp.get_most_cited_cases,
        limit=limit, offset=offset,
    )


# Official Federal Shariat Court live judgment endpoints.


def _run_fsc_provider(function, **kwargs):
    try:
        return function(**kwargs)
    except fsc_judgments.FSCJudgmentError as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Federal Shariat Court provider error: {str(exc)[:1000]}",
        ) from exc


@router.get("/fsc/shariat")
def search_fsc_shariat_judgments(
    current_user: User = Depends(get_current_user),
):
    return _run_fsc_provider(fsc_judgments.fetch_fsc_shariat_records)


@router.get("/fsc/criminal")
def search_fsc_criminal_judgments(
    case_number: str | None = Query(None, max_length=200),
    party_name: str | None = Query(None, max_length=200),
    judge_name: str | None = Query(None, max_length=200),
    subject: str | None = Query(None, max_length=300),
    citation: str | None = Query(None, max_length=120),
    year: str | None = Query(None, pattern=r"^\d{4}$"),
    current_user: User = Depends(get_current_user),
):
    return _run_fsc_provider(
        fsc_judgments.fetch_fsc_criminal_records,
        case_number=case_number or "",
        party_name=party_name or "",
        judge_name=judge_name or "",
        subject=subject or "",
        citation=citation or "",
        year=year or "",
    )


@router.get(
    "/legal-research/{research_run_id}/report",
    response_model=LegalResearchReportResponse,
)
def get_legal_research_report(
    research_run_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    research_run = (
        db.query(ResearchRun)
        .filter(
            ResearchRun.id == research_run_id,
            ResearchRun.user_id == current_user.id,
        )
        .first()
    )

    if research_run is None:
        raise HTTPException(status_code=404, detail="Research run not found")

    issues = (
        db.query(LegalIssue)
        .filter(LegalIssue.case_id == research_run.case_id)
        .order_by(LegalIssue.id.asc())
        .all()
    )

    authorities = (
        db.query(LegalAuthority)
        .filter(LegalAuthority.case_id == research_run.case_id)
        .order_by(LegalAuthority.id.asc())
        .all()
    )

    precedents = (
        db.query(Precedent)
        .filter(Precedent.case_id == research_run.case_id)
        .order_by(Precedent.created_at.desc())
        .all()
    )

    judgment_ids = list({item.judgment_id for item in precedents})
    judgments = (
        db.query(Judgment)
        .filter(Judgment.id.in_(judgment_ids))
        .all()
        if judgment_ids else []
    )

    judgment_analyses = (
        db.query(JudgmentAnalysis)
        .filter(JudgmentAnalysis.research_run_id == research_run.id)
        .order_by(JudgmentAnalysis.id.asc())
        .all()
    )

    sources = (
        db.query(ResearchSource)
        .filter(ResearchSource.research_run_id == research_run.id)
        .order_by(ResearchSource.id.asc())
        .all()
    )

    queries = (
        db.query(ResearchQuery)
        .filter(ResearchQuery.research_run_id == research_run.id)
        .order_by(ResearchQuery.id.asc())
        .all()
    )

    issue_data = [
        {
            "id": item.id,
            "title": item.title,
            "issue_question": item.issue_question,
            "description": item.description,
            "category": item.category,
            "priority": item.priority,
            "confidence": item.confidence,
            "status": item.status,
        }
        for item in issues
    ]

    authority_data = [
        {
            "id": item.id,
            "legal_issue_id": item.legal_issue_id,
            "law_name": item.law_name,
            "provision_type": item.provision_type,
            "provision_number": item.provision_number,
            "provision_title": item.provision_title,
            "provision_text": item.provision_text,
            "jurisdiction": item.jurisdiction,
            "source_url": item.source_url,
            "source_name": item.source_name,
            "verification_status": item.verification_status,
            "effective_date": item.effective_date,
            "amendment_status": item.amendment_status,
        }
        for item in authorities
    ]

    judgment_data = [
        {
            "id": item.id,
            "title": item.title,
            "citation": item.citation,
            "case_number": item.case_number,
            "court": item.court,
            "bench": item.bench,
            "judges": item.judges,
            "decision_date": item.decision_date,
            "source_url": item.source_url,
            "source_name": item.source_name,
            "verification_status": item.verification_status,
            "retrieval_status": item.retrieval_status,
        }
        for item in judgments
    ]

    judgment_analysis_data = [
        {
            "id": item.id,
            "judgment_id": item.judgment_id,
            "legal_issue_id": item.legal_issue_id,
            "summary": item.summary,
            "legal_issues": item.legal_issues,
            "parties_arguments": item.parties_arguments,
            "court_reasoning": item.court_reasoning,
            "holding": item.holding,
            "legal_principles": item.legal_principles,
            "relevant_paragraphs": item.relevant_paragraphs,
            "model_name": item.model_name,
            "analysis_status": item.analysis_status,
            "created_at": item.created_at,
        }
        for item in judgment_analyses
    ]

    precedent_data = [
        {
            "id": item.id,
            "legal_issue_id": item.legal_issue_id,
            "judgment_id": item.judgment_id,
            "classification": item.classification,
            "reasoning": item.reasoning,
            "fact_similarity": item.fact_similarity,
            "issue_similarity": item.issue_similarity,
            "authority_level": item.authority_level,
            "confidence": item.confidence,
            "lawyer_review_status": item.lawyer_review_status,
            "lawyer_notes": item.lawyer_notes,
        }
        for item in precedents
    ]

    return LegalResearchReportResponse(
        research_run=research_run,
        legal_issues=issue_data,
        legal_authorities=authority_data,
        judgments=judgment_data,
        judgment_analyses=judgment_analysis_data,
        precedents=precedent_data,
        research_sources=sources,
        research_queries=queries,
        generated_at=datetime.now(timezone.utc),
    )
