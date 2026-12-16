"""add unique constraint to precedents

Revision ID: 0231ccc6c1f4
Revises: b40734f7ab25
Create Date: 2026-12-06 03:53:38.907009

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0231ccc6c1f4'
down_revision: Union[str, Sequence[str], None] = 'b40734f7ab25'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_unique_constraint(
        "uq_precedents_case_issue_judgment",
        "precedents",
        ["case_id", "legal_issue_id", "judgment_id"]
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint(
        "uq_precedents_case_issue_judgment",
        "precedents",
        type_="unique"
    )
