"""link judgment analyses to research runs and legal issues

Revision ID: be77bc64175d
Revises: 3b03cf53ecb7
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "be77bc64175d"
down_revision: Union[str, Sequence[str], None] = "3b03cf53ecb7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "judgment_analyses",
        sa.Column("research_run_id", sa.Integer(), nullable=True)
    )
    op.add_column(
        "judgment_analyses",
        sa.Column("legal_issue_id", sa.Integer(), nullable=True)
    )

    op.create_index(
        "ix_judgment_analyses_legal_issue_id",
        "judgment_analyses",
        ["legal_issue_id"],
        unique=False
    )
    op.create_index(
        "ix_judgment_analyses_research_run_id",
        "judgment_analyses",
        ["research_run_id"],
        unique=False
    )

    op.create_foreign_key(
        "fk_ja_research_run",
        "judgment_analyses",
        "legal_research_runs",
        ["research_run_id"],
        ["id"]
    )
    op.create_foreign_key(
        "fk_ja_legal_issue",
        "judgment_analyses",
        "legal_issues",
        ["legal_issue_id"],
        ["id"]
    )


def downgrade() -> None:
    op.drop_constraint(
        "fk_ja_legal_issue",
        "judgment_analyses",
        type_="foreignkey"
    )
    op.drop_constraint(
        "fk_ja_research_run",
        "judgment_analyses",
        type_="foreignkey"
    )

    op.drop_index(
        "ix_judgment_analyses_research_run_id",
        table_name="judgment_analyses"
    )
    op.drop_index(
        "ix_judgment_analyses_legal_issue_id",
        table_name="judgment_analyses"
    )

    op.drop_column("judgment_analyses", "legal_issue_id")
    op.drop_column("judgment_analyses", "research_run_id")
