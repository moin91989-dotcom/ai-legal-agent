from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from database import SessionLocal
from models.case import Case
from models.judgment import Judgment
from models.legal_issue import LegalIssue
from models.precedent import Precedent
from models.user import User
from schemas.precedent import (
    PrecedentCreate,
    PrecedentResponse,
    PrecedentReviewUpdate,
)
from utils.auth import get_current_user


router = APIRouter(prefix="/precedents", tags=["Precedents"])


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@router.post("/", response_model=PrecedentResponse, status_code=201)
def create_precedent(
    request: PrecedentCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    case = (
        db.query(Case)
        .filter(
            Case.id == request.case_id,
            Case.user_id == current_user.id,
            Case.is_deleted.is_(False),
        )
        .first()
    )
    if case is None:
        raise HTTPException(status_code=404, detail="Case not found")

    issue = (
        db.query(LegalIssue)
        .filter(
            LegalIssue.id == request.legal_issue_id,
            LegalIssue.case_id == case.id,
        )
        .first()
    )
    if issue is None:
        raise HTTPException(status_code=404, detail="Legal issue not found")

    judgment = (
        db.query(Judgment)
        .filter(Judgment.id == request.judgment_id)
        .first()
    )
    if judgment is None:
        raise HTTPException(status_code=404, detail="Judgment not found")

    existing = (
        db.query(Precedent)
        .filter(
            Precedent.case_id == case.id,
            Precedent.legal_issue_id == issue.id,
            Precedent.judgment_id == judgment.id,
        )
        .first()
    )
    if existing:
        raise HTTPException(
            status_code=409,
            detail="This judgment is already linked to this legal issue",
        )

    precedent = Precedent(**request.model_dump())
    db.add(precedent)
    db.commit()
    db.refresh(precedent)
    return precedent


@router.get("/cases/{case_id}", response_model=list[PrecedentResponse])
def list_case_precedents(
    case_id: int,
    legal_issue_id: int | None = None,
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
    if case is None:
        raise HTTPException(status_code=404, detail="Case not found")

    query = db.query(Precedent).filter(Precedent.case_id == case.id)

    if legal_issue_id is not None:
        query = query.filter(Precedent.legal_issue_id == legal_issue_id)

    return query.order_by(Precedent.created_at.desc()).all()


@router.patch("/{precedent_id}/review", response_model=PrecedentResponse)
def review_precedent(
    precedent_id: int,
    request: PrecedentReviewUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    precedent = (
        db.query(Precedent)
        .join(Case, Case.id == Precedent.case_id)
        .filter(
            Precedent.id == precedent_id,
            Case.user_id == current_user.id,
            Case.is_deleted.is_(False),
        )
        .first()
    )
    if precedent is None:
        raise HTTPException(status_code=404, detail="Precedent not found")

    updates = request.model_dump(exclude_unset=True)
    for field, value in updates.items():
        setattr(precedent, field, value)

    db.commit()
    db.refresh(precedent)
    return precedent
