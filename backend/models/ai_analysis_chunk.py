from sqlalchemy import (
    Column,
    Integer,
    String,
    Text,
    DateTime,
    ForeignKey,
    UniqueConstraint,
)
from sqlalchemy.sql import func

from database import Base


class AIAnalysisChunk(Base):
    __tablename__ = "ai_analysis_chunks"

    id = Column(Integer, primary_key=True, index=True)

    analysis_run_id = Column(
        Integer,
        ForeignKey("ai_analysis_runs.id"),
        nullable=True,
        index=True,
    )

    document_id = Column(
        Integer,
        ForeignKey("documents.id"),
        nullable=False,
        index=True,
    )

    document_hash = Column(String(64), nullable=False)
    chunk_hash = Column(String(64), nullable=False)
    chunk_index = Column(Integer, nullable=False)

    model_name = Column(String(100), nullable=False)
    prompt_version = Column(String(30), nullable=False)

    status = Column(
        String(20),
        nullable=False,
        default="pending",
        server_default="pending",
    )

    result_json = Column(Text, nullable=True)
    error_message = Column(Text, nullable=True)

    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    updated_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    __table_args__ = (
        UniqueConstraint(
            "document_id",
            "document_hash",
            "chunk_index",
            "model_name",
            "prompt_version",
            name="uq_ai_analysis_chunk_cache",
        ),
    )
