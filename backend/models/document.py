from sqlalchemy import Column, Integer, String, Text, DateTime, ForeignKey, Boolean
from sqlalchemy.sql import func


from database import Base


class Document(Base):
    __tablename__ = "documents"

    id = Column(Integer, primary_key=True, index=True)
    case_id = Column(Integer, ForeignKey("cases.id"), nullable=False, index=True)
    filename = Column(String(255), nullable=False)
    file_path = Column(String(500), nullable=False)
    file_type = Column(String(50), nullable=False)
    extracted_text = Column(Text, nullable=True)
    uploaded_at = Column(DateTime(timezone=True), server_default=func.now())

    # Phase 1 additions
    processing_status = Column(
        String(20),
        nullable=False,
        default="pending",
        server_default="pending"
    )
    page_count = Column(Integer, nullable=True)
    is_deleted = Column(
        Boolean,
        nullable=False,
        default=False,
        server_default="false"
    )
    deleted_at = Column(DateTime(timezone=True), nullable=True)