
from datetime import datetime
import json
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator


class LegalResearchCreate(BaseModel):
    research_config: Optional[dict[str, Any]] = None


class LegalResearchStatusResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    case_id: int
    user_id: int
    status: str
    progress: int = Field(ge=0, le=100)
    current_stage: Optional[str] = None
    error_message: Optional[str] = None
    research_config: Optional[dict[str, Any]] = None

    @field_validator("research_config", mode="before")
    @classmethod
    def parse_research_config(cls, value):
        if isinstance(value, str):
            try:
                parsed = json.loads(value)
                return parsed if isinstance(parsed, dict) else None
            except (json.JSONDecodeError, TypeError):
                return None
        return value

    started_at: Optional[datetime] = None
    finished_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime


class ResearchSourceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    research_run_id: int
    source_name: str
    source_type: str
    source_url: str
    content_hash: Optional[str] = None
    verification_status: str
    verification_notes: Optional[str] = None
    accessed_at: datetime
    created_at: datetime


class ResearchQueryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    research_run_id: int
    legal_issue_id: Optional[int] = None
    query_text: str
    query_type: str
    provider: Optional[str] = None
    results_count: int
    created_at: datetime


class LegalResearchReportResponse(BaseModel):
    research_run: LegalResearchStatusResponse
    legal_issues: list[dict[str, Any]] = Field(default_factory=list)
    legal_authorities: list[dict[str, Any]] = Field(default_factory=list)
    judgments: list[dict[str, Any]] = Field(default_factory=list)
    judgment_analyses: list[dict[str, Any]] = Field(default_factory=list)
    precedents: list[dict[str, Any]] = Field(default_factory=list)
    research_sources: list[ResearchSourceResponse] = Field(default_factory=list)
    research_queries: list[ResearchQueryResponse] = Field(default_factory=list)
    generated_at: datetime
