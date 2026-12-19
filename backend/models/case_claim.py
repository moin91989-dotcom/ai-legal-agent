from sqlalchemy import Column, Integer, String, Text, Float, ForeignKey

from database import Base


class CaseClaim(Base):
    __tablename__ = "case_claims"

    id = Column(Integer, primary_key=True, index=True)
    case_id = Column(Integer, ForeignKey("cases.id"), nullable=False, index=True)
    claim_text = Column(Text, nullable=False)
    claim_type = Column(String(50), nullable=True)
    raised_by_party_id = Column(
        Integer,
        ForeignKey("case_parties.id"),
        nullable=True,
        index=True
    )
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