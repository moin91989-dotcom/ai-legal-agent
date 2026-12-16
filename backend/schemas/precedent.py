
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class PrecedentCreate(BaseModel):
    case_id: int = Field(gt=0)
    legal_issue_id: int = Field(gt=0)
    judgment_id: int = Field(gt=0)
    classification: str = Field(
        pattern="^(supporting|adverse|distinguishable)$"
    )
    reasoning: Optional[str] = None
    fact_similarity: Optional[float] = Field(default=None, ge=0, le=100)
    issue_similarity: Optional[float] = Field(default=None, ge=0, le=100)
    authority_level: Optional[str] = Field(default=None, max_length=100)
    confidence: Optional[float] = Field(default=None, ge=0, le=1)


class PrecedentReviewUpdate(BaseModel):
    lawyer_review_status: str = Field(
        pattern="^(pending|approved|rejected|corrected)$"
    )
    lawyer_notes: Optional[str] = None
    classification: Optional[str] = Field(
        default=None,
        pattern="^(supporting|adverse|distinguishable)$"
    )


class PrecedentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    case_id: int
    legal_issue_id: int
    judgment_id: int
    classification: str
    reasoning: Optional[str] = None
    fact_similarity: Optional[float] = None
    issue_similarity: Optional[float] = None
    authority_level: Optional[str] = None
    confidence: Optional[float] = None
    lawyer_review_status: str
    lawyer_notes: Optional[str] = None
    created_at: datetime
    updated_at: datetime
