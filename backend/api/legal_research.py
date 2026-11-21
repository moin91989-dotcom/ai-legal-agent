from datetime import datetime, timezone
import json

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from sqlalchemy.orm import Session

from database import SessionLocal
from models.case import Case
from models.research_run import ResearchRun
from models.user import User
from schemas.legal_research import (
    LegalResearchCreate,
    LegalResearchStatusResponse,
)
from services.legal_research.research_executor import (
    execute_legal_research,
)
from utils.auth import get_current_user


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
