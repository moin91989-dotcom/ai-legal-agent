
from datetime import date, datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class JudgmentCreate(BaseModel):
    title: str = Field(min_length=3, max_length=500)
    citation: Optional[str] = Field(default=None, max_length=255)
    case_number: Optional[str] = Field(default=None, max_length=255)
    court: str = Field(min_length=2, max_length=255)
    bench: Optional[str] = None
    judges: Optional[str] = None
    decision_date: Optional[date] = None
    judgment_text: Optional[str] = None
    source_url: Optional[str] = None
    source_name: Optional[str] = Field(default=None, max_length=255)


class JudgmentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    citation: Optional[str] = None
    case_number: Optional[str] = None
    court: str
    bench: Optional[str] = None
    judges: Optional[str] = None
    decision_date: Optional[date] = None
    judgment_text: Optional[str] = None
    source_url: Optional[str] = None
    source_name: Optional[str] = None
    verification_status: str
    content_hash: Optional[str] = None
    created_at: datetime
    updated_at: datetime


class JudgmentAnalysisCreate(BaseModel):
    judgment_id: int = Field(gt=0)


class JudgmentAnalysisResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    judgment_id: int
    summary: Optional[str] = None
    legal_issues: Optional[str] = None
    parties_arguments: Optional[str] = None
    court_reasoning: Optional[str] = None
    holding: Optional[str] = None
    legal_principles: Optional[str] = None
    relevant_paragraphs: Optional[str] = None
    model_name: Optional[str] = None
    analysis_status: str
    created_at: datetime
