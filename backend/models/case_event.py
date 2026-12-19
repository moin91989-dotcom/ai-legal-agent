from sqlalchemy import Column, Integer, Text, Date, Float, ForeignKey

from database import Base


class CaseEvent(Base):
    __tablename__ = "case_events"

    id = Column(Integer, primary_key=True, index=True)
    case_id = Column(Integer, ForeignKey("cases.id"), nullable=False, index=True)
    event_date = Column(Date, nullable=True)
    event_description = Column(Text, nullable=False)
    event_order = Column(Integer, nullable=True)
    source_document_id = Column(
        Integer,
        ForeignKey("documents.id"),
        nullable=True,
        index=True
    )
    source_snippet = Column(Text, nullable=True)
    page_number = Column(Integer, nullable=True)
    extraction_confidence = Column(Float, nullable=True)
    ai_analysis_run_id = Column(
        Integer,
        ForeignKey("ai_analysis_runs.id"),
        nullable=True,
        index=True
    )