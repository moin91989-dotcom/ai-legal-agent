from sqlalchemy import Column, Integer, String, Text, DateTime, ForeignKey

from database import Base


class AIAnalysisRun(Base):
    __tablename__ = "ai_analysis_runs"

    id = Column(Integer, primary_key=True, index=True)
    case_id = Column(Integer, ForeignKey("cases.id"), nullable=False, index=True)
    run_type = Column(String(50), nullable=False)
    model_name = Column(String(100), nullable=True)
    status = Column(
        String(20),
        nullable=False,
        default="queued",
        server_default="queued"
    )
    started_at = Column(DateTime(timezone=True), nullable=True)
    finished_at = Column(DateTime(timezone=True), nullable=True)
    error_message = Column(Text, nullable=True)