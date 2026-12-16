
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


class ResearchQuery(Base):
    __tablename__ = "research_queries"

    id = Column(Integer, primary_key=True, index=True)

    research_run_id = Column(
        Integer,
        ForeignKey("legal_research_runs.id"),
        nullable=False,
        index=True
    )

    legal_issue_id = Column(
        Integer,
        ForeignKey("legal_issues.id"),
        nullable=True,
        index=True
    )

    query_text = Column(Text, nullable=False)

    query_type = Column(
        String(50),
        nullable=False
    )

    provider = Column(String(100), nullable=True)

    results_count = Column(
        Integer,
        nullable=False,
        default=0,
        server_default="0"
    )

    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now()
    )
