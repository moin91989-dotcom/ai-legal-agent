
from sqlalchemy import (
    Column,
    Integer,
    String,
    Text,
    Float,
    DateTime,
    ForeignKey,
    func
)

from database import Base


class LegalIssue(Base):
    __tablename__ = "legal_issues"

    id = Column(Integer, primary_key=True, index=True)

    case_id = Column(
        Integer,
        ForeignKey("cases.id"),
        nullable=False,
        index=True
    )

    ai_analysis_run_id = Column(
        Integer,
        ForeignKey("ai_analysis_runs.id"),
        nullable=True,
        index=True
    )

    title = Column(String(255), nullable=False)

    issue_question = Column(Text, nullable=False)

    description = Column(Text, nullable=True)

    category = Column(String(100), nullable=True)

    priority = Column(
        Integer,
        nullable=False,
        default=3,
        server_default="3"
    )

    confidence = Column(Float, nullable=True)

    status = Column(
        String(30),
        nullable=False,
        default="proposed",
        server_default="proposed"
    )

    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now()
    )

    updated_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now()
    )
