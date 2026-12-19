from sqlalchemy import Column, Integer, String, Text, Float, ForeignKey

from database import Base


class CaseParty(Base):
    __tablename__ = "case_parties"

    id = Column(Integer, primary_key=True, index=True)
    case_id = Column(Integer, ForeignKey("cases.id"), nullable=False, index=True)
    name = Column(String(255), nullable=False)
    role = Column(String(50), nullable=True)
    description = Column(Text, nullable=True)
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