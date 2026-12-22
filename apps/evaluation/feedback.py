"""Human labels and measured review coverage; never infer success from acceptance."""

import time

from sqlalchemy import select
from sqlalchemy.orm import Session

from apps.evaluation.models import EvaluationDecision, EvaluationRun, FeedbackEvent
from apps.sources.models import SourceVersion

LABELS = {
    "judgment": {"accepted", "rejected", "uncertain"},
    "outcome": {"pending", "acted", "success", "failure"},
}


def record_feedback(
    session: Session, decision_id: int, kind: str, value: str, note: str = ""
) -> FeedbackEvent:
    if kind not in LABELS or value not in LABELS[kind] or len(note) > 2000:
        raise ValueError("Invalid feedback value or note length")
    if session.get(EvaluationDecision, decision_id) is None:
        raise ValueError("Decision not found")
    event = FeedbackEvent(
        decision_id=decision_id, kind=kind, value=value, note=note, recorded_at=int(time.time())
    )
    session.add(event)
    session.flush()
    return event


def latest_labels(
    session: Session, decision_ids: list[int]
) -> dict[tuple[int, str], FeedbackEvent]:
    labels = {}
    if decision_ids:
        for event in session.scalars(
            select(FeedbackEvent)
            .where(FeedbackEvent.decision_id.in_(decision_ids))
            .order_by(FeedbackEvent.id)
        ):
            labels[event.decision_id, event.kind] = event
    return labels


def metrics(session: Session, run_id: int, k: int = 3) -> dict:
    if not 1 <= k <= 20:
        raise ValueError("Top-k must be between 1 and 20")
    run = session.get(EvaluationRun, run_id)
    if run is None:
        raise ValueError("Evaluation run not found")
    decisions = list(
        session.scalars(
            select(EvaluationDecision)
            .join(SourceVersion, EvaluationDecision.source_version_id == SourceVersion.id)
            .where(EvaluationDecision.run_id == run_id)
            .order_by(EvaluationDecision.score.desc(), SourceVersion.record_id)
        )
    )
    candidates = [d for d in decisions if d.disposition == "qualified"]
    candidates += [d for d in decisions if d.disposition == "review"]
    top = candidates[:k]
    labels = latest_labels(session, [d.id for d in decisions])

    def label(decision_id: int, kind: str) -> str | None:
        event = labels.get((decision_id, kind))
        return event.value if event else None

    accepted = sum(label(d.id, "judgment") == "accepted" for d in top)
    rejected = sum(label(d.id, "judgment") == "rejected" for d in top)
    judged = accepted + rejected
    top_ids = {d.id for d in top}
    missed = [
        d.id for d in decisions if d.id not in top_ids and label(d.id, "judgment") == "accepted"
    ]
    outcome_counts = {
        value: sum(label(d.id, "outcome") == value for d in decisions)
        for value in sorted(LABELS["outcome"])
    }
    # Unknown judgments are not negatives. Coverage makes the uncertainty explicit.
    return {
        "run_id": run_id,
        "mode": run.mode,
        "top_k": k,
        "top_count": len(top),
        "top_accepted": accepted,
        "top_rejected": rejected,
        "top_unjudged": len(top) - judged,
        "precision_among_judged": accepted / judged if judged else None,
        "judgment_coverage": judged / len(top) if top else None,
        "known_accepted_outside_top": missed,
        "outcomes": outcome_counts,
        "outcomes_unreported": len(decisions) - sum(outcome_counts.values()),
        "ai_cost": 0,
        "cost_note": "No model calls in this evaluator; infrastructure costs not measured",
    }
