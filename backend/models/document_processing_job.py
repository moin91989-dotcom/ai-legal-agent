from sqlalchemy import Column, Integer, String, Text, DateTime, ForeignKey

from database import Base


class DocumentProcessingJob(Base):
    __tablename__ = "document_processing_jobs"

    id = Column(Integer, primary_key=True, index=True)
    document_id = Column(Integer, ForeignKey("documents.id"), nullable=False, index=True)
    job_type = Column(String(30), nullable=False)
    status = Column(String(20), nullable=False, default="queued", server_default="queued")
    error_message = Column(Text, nullable=True)
    started_at = Column(DateTime(timezone=True), nullable=True)
    finished_at = Column(DateTime(timezone=True), nullable=True)