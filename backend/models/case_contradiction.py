from sqlalchemy import (
    Column,
    Integer,
    String,
    Text,
    Float,
    DateTime,
    ForeignKey,
    func,
)

from database import Base


class CaseContradiction(Base):
    __tablename__ = "case_contradictions"

    id = Column(Integer, primary_key=True, index=True)

    case_id = Column(
        Integer,
        ForeignKey("cases.id"),
        nullable=False,
        index=True,
    )

    ai_analysis_run_id = Column(
        Integer,
        ForeignKey("ai_analysis_runs.id"),
        nullable=False,
        index=True,
    )

    conflict_type = Column(String(50), nullable=False)

    source_a_type = Column(String(20), nullable=False)
    source_a_record_id = Column(Integer, nullable=False)
    source_a_text = Column(Text, nullable=False)
    source_a_document_id = Column(
        Integer,
        ForeignKey("documents.id"),
        nullable=True,
    )
    source_a_document_name = Column(String(255), nullable=True)
    source_a_page_number = Column(Integer, nullable=True)
    source_a_snippet = Column(Text, nullable=True)

    source_b_type = Column(String(20), nullable=False)
    source_b_record_id = Column(Integer, nullable=False)
    source_b_text = Column(Text, nullable=False)
    source_b_document_id = Column(
        Integer,
        ForeignKey("documents.id"),
        nullable=True,
    )
    source_b_document_name = Column(String(255), nullable=True)
    source_b_page_number = Column(Integer, nullable=True)
    source_b_snippet = Column(Text, nullable=True)

    explanation = Column(Text, nullable=False)
    confidence = Column(Float, nullable=True)
    severity = Column(
        String(20),
        nullable=False,
        default="medium",
        server_default="medium",
    )

    review_status = Column(
        String(20),
        nullable=False,
        default="needs_review",
        server_default="needs_review",
        index=True,
    )
    review_note = Column(Text, nullable=True)
    reviewed_at = Column(DateTime(timezone=True), nullable=True)

    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
