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


class JudgmentAnalysis(Base):
    __tablename__ = "judgment_analyses"

    id = Column(Integer, primary_key=True, index=True)

    judgment_id = Column(
        Integer,
        ForeignKey("judgments.id"),
        nullable=False,
        index=True
    )

    research_run_id = Column(
        Integer,
        ForeignKey("legal_research_runs.id"),
        nullable=True,
        index=True
    )

    legal_issue_id = Column(
        Integer,
        ForeignKey("legal_issues.id"),
        nullable=True,
        index=True
    )

    summary = Column(Text, nullable=True)
    legal_issues = Column(Text, nullable=True)
    parties_arguments = Column(Text, nullable=True)
    court_reasoning = Column(Text, nullable=True)
    holding = Column(Text, nullable=True)
    legal_principles = Column(Text, nullable=True)
    relevant_paragraphs = Column(Text, nullable=True)

    model_name = Column(String(100), nullable=True)

    analysis_status = Column(
        String(30),
        nullable=False,
        default="completed",
        server_default="completed"
    )

    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now()
    )
