from sqlalchemy import JSON, BigInteger, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from database.base import Base


class LearningProposal(Base):
    __tablename__ = "learning_proposals"
    __table_args__ = (
        UniqueConstraint("goal_hash", "mode", "dataset_hash", name="uq_learning_dataset"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    goal_hash: Mapped[str] = mapped_column(String(64))
    mode: Mapped[str] = mapped_column(String(16))
    dataset_hash: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[int] = mapped_column(BigInteger)
    status: Mapped[str] = mapped_column(String(32))
    baseline_weights: Mapped[dict] = mapped_column(JSON)
    candidate_weights: Mapped[dict | None] = mapped_column(JSON)
    metrics: Mapped[dict] = mapped_column(JSON)
