from datetime import datetime
from typing import Optional

from pydantic import BaseModel


class DocumentUploadResponse(BaseModel):
    id: int
    case_id: int
    filename: str
    file_type: str
    processing_status: str
    page_count: Optional[int] = None
    uploaded_at: datetime
    processing_job_id: int
    processing_job_status: str

    class Config:
        from_attributes = True