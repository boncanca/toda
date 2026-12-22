"""Store immutable, review-only learning proposals."""

import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "learning_proposals",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("goal_hash", sa.String(64), nullable=False),
        sa.Column("mode", sa.String(16), nullable=False),
        sa.Column("dataset_hash", sa.String(64), nullable=False),
        sa.Column("created_at", sa.BigInteger(), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("baseline_weights", sa.JSON(), nullable=False),
        sa.Column("candidate_weights", sa.JSON(), nullable=True),
        sa.Column("metrics", sa.JSON(), nullable=False),
        sa.UniqueConstraint("goal_hash", "mode", "dataset_hash", name="uq_learning_dataset"),
    )


def downgrade() -> None:
    op.drop_table("learning_proposals")
