"""Persist evaluation goals and decisions."""

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "evaluation_runs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("goal_name", sa.String(64), nullable=False),
        sa.Column("goal_hash", sa.String(64), nullable=False),
        sa.Column("goal_snapshot", sa.JSON(), nullable=False),
        sa.Column("evaluator", sa.String(64), nullable=False),
        sa.Column("mode", sa.String(16), nullable=False),
        sa.Column("evaluated_at", sa.BigInteger(), nullable=False),
    )
    op.create_index("ix_evaluation_runs_goal_name", "evaluation_runs", ["goal_name"])
    op.create_table(
        "evaluation_decisions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("run_id", sa.Integer(), sa.ForeignKey("evaluation_runs.id"), nullable=False),
        sa.Column(
            "source_version_id", sa.Integer(), sa.ForeignKey("source_versions.id"), nullable=False
        ),
        sa.Column("source_name", sa.String(64), nullable=False),
        sa.Column("disposition", sa.String(16), nullable=False),
        sa.Column("score", sa.Integer(), nullable=False),
        sa.Column("reasons", sa.JSON(), nullable=False),
        sa.Column("breakdown", sa.JSON(), nullable=False),
        sa.UniqueConstraint("run_id", "source_version_id", name="uq_evaluated_version"),
    )
    op.create_index("ix_evaluation_decisions_run_id", "evaluation_decisions", ["run_id"])


def downgrade() -> None:
    op.drop_table("evaluation_decisions")
    op.drop_table("evaluation_runs")
