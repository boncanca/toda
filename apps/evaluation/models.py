"""Immutable evaluation runs and decisions, linked to source versions."""

from sqlalchemy import JSON, BigInteger, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from database.base import Base


class EvaluationRun(Base):
    __tablename__ = "evaluation_runs"

    id: Mapped[int] = mapped_column(primary_key=True)
    goal_name: Mapped[str] = mapped_column(String(64), index=True)
    goal_hash: Mapped[str] = mapped_column(String(64))
    goal_snapshot: Mapped[dict] = mapped_column(JSON)
    evaluator: Mapped[str] = mapped_column(String(64))
    mode: Mapped[str] = mapped_column(String(16))
    evaluated_at: Mapped[int] = mapped_column(BigInteger)


class EvaluationDecision(Base):
    __tablename__ = "evaluation_decisions"
    __table_args__ = (UniqueConstraint("run_id", "source_version_id", name="uq_evaluated_version"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("evaluation_runs.id"), index=True)
    source_version_id: Mapped[int] = mapped_column(ForeignKey("source_versions.id"))
    source_name: Mapped[str] = mapped_column(String(64))
    disposition: Mapped[str] = mapped_column(String(16))
    score: Mapped[int]
    reasons: Mapped[list] = mapped_column(JSON)
    breakdown: Mapped[dict] = mapped_column(JSON)


class FeedbackEvent(Base):
    """Append-only human annotation; acceptance and delivery outcomes are independent."""

    __tablename__ = "feedback_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    decision_id: Mapped[int] = mapped_column(ForeignKey("evaluation_decisions.id"), index=True)
    kind: Mapped[str] = mapped_column(String(16))
    value: Mapped[str] = mapped_column(String(16))
    note: Mapped[str] = mapped_column(String(2000))
    recorded_at: Mapped[int] = mapped_column(BigInteger)
