"""initial schema: analysis_runs

Revision ID: 0001
Revises:
Create Date: 2026-07-02
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0001"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "analysis_runs",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("phase", sa.String(length=32), nullable=False),
        sa.Column("owui_user_id", sa.String(length=128), nullable=True),
        sa.Column("input_text", sa.Text(), nullable=False, server_default=""),
        sa.Column("output_text", sa.Text(), nullable=False, server_default=""),
        sa.Column("meta", sa.JSON(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_analysis_runs_phase", "analysis_runs", ["phase"])
    op.create_index("ix_analysis_runs_owui_user_id", "analysis_runs", ["owui_user_id"])


def downgrade() -> None:
    op.drop_index("ix_analysis_runs_owui_user_id", table_name="analysis_runs")
    op.drop_index("ix_analysis_runs_phase", table_name="analysis_runs")
    op.drop_table("analysis_runs")
