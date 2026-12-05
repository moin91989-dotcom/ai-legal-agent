
from sqlalchemy import (
    Column,
    Integer,
    String,
    Text,
    Float,
    DateTime,
    ForeignKey,
    func,
    UniqueConstraint
)

from database import Base


class Precedent(Base):
    __tablename__ = "precedents"

    __table_args__ = (
        UniqueConstraint(
            "case_id",
            "legal_issue_id",
            "judgment_id",
            name="uq_precedents_case_issue_judgment"
        ),
    )

    id = Column(Integer, primary_key=True, index=True)

    case_id = Column(
        Integer,
        ForeignKey("cases.id"),
        nullable=False,
        index=True
    )

    legal_issue_id = Column(
        Integer,
        ForeignKey("legal_issues.id"),
        nullable=False,
        index=True
    )

    judgment_id = Column(
        Integer,
        ForeignKey("judgments.id"),
        nullable=False,
        index=True
    )

    classification = Column(
        String(30),
        nullable=False,
        index=True
    )

    reasoning = Column(Text, nullable=True)

    fact_similarity = Column(Float, nullable=True)

    issue_similarity = Column(Float, nullable=True)

    authority_level = Column(String(100), nullable=True)

    confidence = Column(Float, nullable=True)

    lawyer_review_status = Column(
        String(30),
        nullable=False,
        default="pending",
        server_default="pending"
    )

    lawyer_notes = Column(Text, nullable=True)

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
