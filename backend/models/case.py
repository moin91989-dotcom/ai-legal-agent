from sqlalchemy import Column, Integer, String, Text, DateTime, ForeignKey, Boolean
from sqlalchemy.sql import func

from database import Base


class Case(Base):
    __tablename__ = "cases"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    case_name = Column(String(255), nullable=False)
    case_number = Column(String(100), nullable=True)
    case_type = Column(String(100), nullable=True)
    description = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now()
    )

    # Phase 1 additions
    status = Column(
        String(20),
        nullable=False,
        default="open",
        server_default="open"
    )
    is_deleted = Column(
        Boolean,
        nullable=False,
        default=False,
        server_default="false"
    )
    deleted_at = Column(DateTime(timezone=True), nullable=True)