
from datetime import date, datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class LegalAuthorityCreate(BaseModel):
    law_name: str = Field(min_length=2, max_length=500)
    provision_type: str = Field(min_length=2, max_length=50)
    provision_number: str = Field(min_length=1, max_length=100)
    provision_title: Optional[str] = Field(default=None, max_length=500)
    provision_text: Optional[str] = None
    jurisdiction: str = Field(default="Pakistan", max_length=100)
    source_url: Optional[str] = None
    source_name: Optional[str] = Field(default=None, max_length=255)


class LegalAuthorityUpdate(BaseModel):
    law_name: Optional[str] = Field(default=None, min_length=2, max_length=500)
    provision_type: Optional[str] = Field(default=None, max_length=50)
    provision_number: Optional[str] = Field(default=None, max_length=100)
    provision_title: Optional[str] = Field(default=None, max_length=500)
    provision_text: Optional[str] = None
    jurisdiction: Optional[str] = Field(default=None, max_length=100)
    source_url: Optional[str] = None
    source_name: Optional[str] = Field(default=None, max_length=255)
    verification_status: Optional[str] = Field(default=None, max_length=30)
    effective_date: Optional[date] = None
    amendment_status: Optional[str] = Field(default=None, max_length=50)


class LegalAuthorityResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    case_id: int
    legal_issue_id: Optional[int] = None
    law_name: str
    provision_type: str
    provision_number: str
    provision_title: Optional[str] = None
    provision_text: Optional[str] = None
    jurisdiction: str
    source_url: Optional[str] = None
    source_name: Optional[str] = None
    verification_status: str
    effective_date: Optional[date] = None
    amendment_status: Optional[str] = None
    created_at: datetime
    updated_at: datetime
