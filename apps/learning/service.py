"""Construct offline samples from human judgments, without future-label leakage."""

import os
import time
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from apps.evaluation.models import EvaluationDecision, EvaluationRun, FeedbackEvent
from apps.evaluation.procurement import EVALUATOR_VERSION
from apps.goals.schema import Goal, Weights
from apps.learning.models import LearningProposal
from apps.learning.tuning import ALGORITHM, Example, fingerprint_data, tune
from apps.sources.collection import digest
from apps.sources.models import SourceRecord, SourceVersion


def policy_hash(snapshot: dict) -> str:
    return digest({key: value for key, value in snapshot.items() if key != "eligibility_reviews"})


def samples(session: Session, goal: Goal, mode: str) -> list[Example]:
    if mode not in {"fixture", "live"}:
        raise ValueError("Invalid learning mode")
    policy = policy_hash(goal.model_dump(mode="json"))
    baseline = goal.weights.model_dump()
    rows = session.execute(
        select(FeedbackEvent, EvaluationDecision, EvaluationRun, SourceRecord)
        .join(EvaluationDecision, FeedbackEvent.decision_id == EvaluationDecision.id)
        .join(EvaluationRun, EvaluationDecision.run_id == EvaluationRun.id)
        .join(SourceVersion, EvaluationDecision.source_version_id == SourceVersion.id)
        .join(SourceRecord, SourceVersion.record_id == SourceRecord.id)
        .where(
            EvaluationRun.goal_name == goal.name,
            EvaluationRun.mode == mode,
            EvaluationRun.evaluator == EVALUATOR_VERSION,
            FeedbackEvent.kind == "judgment",
            EvaluationDecision.disposition.in_(["qualified", "review"]),
        )
        .order_by(FeedbackEvent.id)
    )
    effective = {}
    for event, decision, run, record in rows:
        if policy_hash(run.goal_snapshot["goal"]) != policy:
            continue
        effective[decision.id] = (event, decision, run, record)
    examples = []
    for event, decision, run, record in effective.values():
        if event.value not in {"accepted", "rejected"} or event.recorded_at < run.evaluated_at:
            continue
        features = {
            key: decision.breakdown.get(key, 0) / weight if weight else 0.0
            for key, weight in baseline.items()
        }
        examples.append(
            Example(
                identity=digest([record.scope, record.external_id]),
                decision_id=decision.id,
                feedback_id=event.id,
                evaluated_at=run.evaluated_at,
                reviewed_at=event.recorded_at,
                qualified=decision.disposition == "qualified",
                label=event.value == "accepted",
                features=features,
            )
        )
    return examples


def propose(session: Session, goal: Goal, mode: str) -> LearningProposal:
    goal_hash = digest(goal.model_dump(mode="json"))
    examples = samples(session, goal, mode)
    dataset_hash = digest([ALGORITHM, fingerprint_data(examples)])
    previous = session.scalar(
        select(LearningProposal).where(
            LearningProposal.goal_hash == goal_hash,
            LearningProposal.mode == mode,
            LearningProposal.dataset_hash == dataset_hash,
        )
    )
    if previous:
        return previous
    baseline = goal.weights.model_dump()
    result = tune(examples, baseline)
    proposal = LearningProposal(
        goal_hash=goal_hash,
        mode=mode,
        dataset_hash=dataset_hash,
        created_at=int(time.time()),
        status=result["status"],
        baseline_weights=baseline,
        candidate_weights=result["candidate"],
        metrics=result["metrics"],
    )
    session.add(proposal)
    session.flush()
    return proposal


def summary(proposal: LearningProposal) -> dict:
    return {
        key: getattr(proposal, key)
        for key in (
            "id",
            "goal_hash",
            "mode",
            "dataset_hash",
            "created_at",
            "status",
            "baseline_weights",
            "candidate_weights",
            "metrics",
        )
    }


def export_reviewed(proposal: LearningProposal, goal: Goal, output: Path) -> None:
    if (
        proposal.mode != "live"
        or proposal.status != "review_required"
        or not proposal.candidate_weights
    ):
        raise ValueError("Only a passing live-data proposal may be exported for human adoption")
    if proposal.goal_hash != digest(goal.model_dump(mode="json")):
        raise ValueError("Goal changed since the proposal; reevaluate first")
    updated = goal.model_copy(
        update={"weights": Weights.model_validate(proposal.candidate_weights)}
    )
    # Exclusive creation ensures the original goal stays available for rollback.
    fd = os.open(output, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as stream:
        stream.write(updated.model_dump_json(indent=2) + "\n")
