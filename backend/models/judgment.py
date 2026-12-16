
from sqlalchemy import (
    Column,
    Integer,
    String,
    Text,
    Date,
    DateTime,
    func
)

from database import Base


class Judgment(Base):
    __tablename__ = "judgments"

    id = Column(Integer, primary_key=True, index=True)

    external_case_id = Column(
        Integer,
        nullable=True,
        unique=True,
        index=True
    )

    title = Column(String(500), nullable=False, index=True)

    citation = Column(String(255), nullable=True, index=True)

    case_number = Column(Text, nullable=True)

    court = Column(String(255), nullable=False, index=True)

    bench = Column(Text, nullable=True)

    judges = Column(Text, nullable=True)

    decision_date = Column(Date, nullable=True, index=True)

    judgment_text = Column(Text, nullable=True)

    retrieval_status = Column(
        String(30),
        nullable=False,
        default="pending",
        server_default="pending",
        index=True
    )

    retrieval_attempts = Column(
        Integer,
        nullable=False,
        default=0,
        server_default="0"
    )

    retrieval_error = Column(Text, nullable=True)

    retrieved_at = Column(DateTime(timezone=True), nullable=True)

    source_url = Column(Text, nullable=True)

    source_name = Column(String(255), nullable=True)

    verification_status = Column(
        String(30),
        nullable=False,
        default="unverified",
        server_default="unverified"
    )

    content_hash = Column(
        String(64),
        nullable=True,
        unique=True,
        index=True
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

