from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config
from sqlalchemy import pool

from database import Base, engine

# Import existing models so Alembic can see their tables
from models.user import User
from models.case import Case
from models.document import Document
from models.document_processing_job import DocumentProcessingJob
from models.case_party import CaseParty
from models.case_fact import CaseFact
from models.case_event import CaseEvent
from models.case_claim import CaseClaim
from models.case_contradiction import CaseContradiction
from models.ai_analysis_run import AIAnalysisRun
from models.case_summary import CaseSummary
from models.legal_issue import LegalIssue
from models.judgment import Judgment
from models.legal_authority import LegalAuthority
from models.judgment_analysis import JudgmentAnalysis
from models.precedent import Precedent
from models.research_run import ResearchRun
from models.research_source import ResearchSource
from models.research_query import ResearchQuery
from models.ai_analysis_chunk import AIAnalysisChunk

# Alembic Config object
config = context.config


# Configure Python logging
if config.config_file_name is not None:
    fileConfig(config.config_file_name)


# SQLAlchemy metadata used by Alembic autogenerate
target_metadata = Base.metadata


def run_migrations_offline() -> None:
    """Run migrations in offline mode."""

    url = config.get_main_option("sqlalchemy.url")

    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations in online mode."""

    with engine.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
        )

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
