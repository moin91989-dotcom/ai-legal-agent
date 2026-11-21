
from sqlalchemy import (
    Column,
    Integer,
    String,
    Text,
    DateTime,
    ForeignKey,
    func
)

from database import Base


class ResearchSource(Base):
    __tablename__ = "research_sources"

    id = Column(Integer, primary_key=True, index=True)

    research_run_id = Column(
        Integer,
        ForeignKey("legal_research_runs.id"),
        nullable=False,
        index=True
    )

    source_name = Column(String(255), nullable=False)

    source_type = Column(
        String(50),
        nullable=False
    )

    source_url = Column(Text, nullable=False)

    content_hash = Column(String(64), nullable=True, index=True)

    verification_status = Column(
        String(30),
        nullable=False,
        default="unverified",
        server_default="unverified"
    )

    verification_notes = Column(Text, nullable=True)

    accessed_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now()
    )

    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now()
    )
