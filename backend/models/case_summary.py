from sqlalchemy import Column, Integer, Text, DateTime, Boolean, ForeignKey
from sqlalchemy.sql import func

from database import Base


class CaseSummary(Base):
    __tablename__ = "case_summaries"

    id = Column(Integer, primary_key=True, index=True)
    case_id = Column(Integer, ForeignKey("cases.id"), nullable=False, index=True)
    summary_text = Column(Text, nullable=False)
    generated_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now()
    )
    is_current = Column(
        Boolean,
        nullable=False,
        default=False,
        server_default="false"
    )
    ai_analysis_run_id = Column(
        Integer,
        ForeignKey("ai_analysis_runs.id"),
        nullable=False,
        index=True
    )