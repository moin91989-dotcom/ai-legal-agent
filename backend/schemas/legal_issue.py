
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class LegalIssueCreate(BaseModel):
    title: str = Field(min_length=3, max_length=255)
    issue_question: str = Field(min_length=5)
    description: Optional[str] = None
    category: Optional[str] = Field(default=None, max_length=100)
    priority: int = Field(default=3, ge=1, le=5)


class LegalIssueUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=3, max_length=255)
    issue_question: Optional[str] = Field(default=None, min_length=5)
    description: Optional[str] = None
    category: Optional[str] = Field(default=None, max_length=100)
    priority: Optional[int] = Field(default=None, ge=1, le=5)
    status: Optional[str] = Field(default=None, max_length=30)


class LegalIssueResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    case_id: int
    ai_analysis_run_id: Optional[int] = None
    title: str
    issue_question: str
    description: Optional[str] = None
    category: Optional[str] = None
    priority: int
    confidence: Optional[float] = None
    status: str
    created_at: datetime
    updated_at: datetime
