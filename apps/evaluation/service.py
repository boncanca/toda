"""Evaluate only the selected procurement sources; store evidence-linked decisions."""

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from apps.evaluation.models import EvaluationDecision, EvaluationRun
from apps.evaluation.procurement import EVALUATOR_VERSION, evaluate_record
from apps.goals.schema import Goal
from apps.sources.collection import digest, source_scope
from apps.sources.models import CollectionRun, SourceRecord, SourceVersion
from apps.sources.registry import Source


def run_evaluation(
    factory: sessionmaker,
    goal: Goal,
    sources: dict[str, Source],
    *,
    mode: str = "live",
    now: datetime | None = None,
) -> dict:
    if mode not in {"live", "fixture"}:
        raise ValueError("Invalid evaluation mode")
    selected = []
    scopes = set()
    for name in goal.sources:
        source = sources.get(name)
        if source is None or not source.enabled or source.kind != "procurement":
            raise ValueError(f"Goal source {name} must be an enabled procurement source")
        scope = source_scope(source, mode)
        if scope in scopes:
            raise ValueError("Goal contains duplicate source endpoints")
        scopes.add(scope)
        selected.append((name, source, scope))

    evaluated_at = now or datetime.now(UTC)
    if evaluated_at.tzinfo is None:
        raise ValueError("Evaluation timestamp requires a timezone")
    snapshot = goal.model_dump(mode="json")
    with factory.begin() as session:
        run = EvaluationRun(
            goal_name=goal.name,
            goal_hash=digest(snapshot),
            goal_snapshot=snapshot,
            evaluator=EVALUATOR_VERSION,
            mode=mode,
            evaluated_at=int(evaluated_at.timestamp()),
        )
        session.add(run)
        session.flush()
        source_statuses = []
        for name, source, scope in selected:
            latest = session.scalar(
                select(CollectionRun)
                .where(CollectionRun.scope == scope)
                .order_by(CollectionRun.id.desc())
                .limit(1)
            )
            status = latest.status if latest else "never_collected"
            # An old success is not proof that an open opportunity is still current.
            overdue = latest is None or (
                not 0 <= run.evaluated_at - latest.observed_at <= source.interval_minutes * 60
            )
            source_statuses.append(
                {
                    "source": name,
                    "scope": scope,
                    "collection_run_id": latest.id if latest else None,
                    "status": status,
                    "overdue": overdue,
                }
            )
            rows = session.execute(
                select(SourceRecord, SourceVersion)
                .join(
                    SourceVersion,
                    (SourceVersion.record_id == SourceRecord.id)
                    & (SourceVersion.version == SourceRecord.current_version),
                )
                .where(SourceRecord.scope == scope)
            ).all()
            for record, version in rows:
                stale = overdue or status != "success" or record.last_seen_run_id != latest.id
                decision = evaluate_record(
                    goal, record, version, now=evaluated_at, stale=stale, source_name=name
                )
                session.add(
                    EvaluationDecision(
                        run_id=run.id,
                        source_version_id=version.id,
                        source_name=name,
                        disposition=decision.disposition,
                        score=decision.score,
                        reasons=decision.reasons,
                        breakdown=decision.breakdown,
                    )
                )
        session.flush()
        # Persist the source status observations alongside the goal snapshot.
        run.goal_snapshot = {"goal": snapshot, "source_statuses": source_statuses}
        return {"run_id": run.id, "counts": report(session, run.id)["counts"]}


def report(session: Session, run_id: int, limit: int = 3) -> dict:
    if not 1 <= limit <= 20:
        raise ValueError("Report limit must be between 1 and 20")
    run = session.get(EvaluationRun, run_id)
    if run is None:
        raise ValueError("Evaluation run not found")
    rows = session.execute(
        select(EvaluationDecision, SourceVersion, SourceRecord)
        .join(SourceVersion, EvaluationDecision.source_version_id == SourceVersion.id)
        .join(SourceRecord, SourceVersion.record_id == SourceRecord.id)
        .where(EvaluationDecision.run_id == run_id)
        .order_by(EvaluationDecision.score.desc(), SourceRecord.id)
    ).all()
    groups: dict[str, list[dict]] = {
        key: [] for key in ("qualified", "review", "watch", "excluded")
    }
    for decision, version, record in rows:
        groups[decision.disposition].append(
            {
                "decision_id": decision.id,
                "external_id": record.external_id,
                "title": version.title,
                "source": decision.source_name,
                "url": version.source_url,
                "evidence_version": version.version,
                "content_hash": version.content_hash,
                "score": decision.score,
                "breakdown": decision.breakdown,
                "reasons": decision.reasons,
            }
        )
    return {
        "run_id": run.id,
        "goal": run.goal_name,
        "goal_hash": run.goal_hash,
        "mode": run.mode,
        "evaluator": run.evaluator,
        "evaluated_at": run.evaluated_at,
        "source_statuses": run.goal_snapshot["source_statuses"],
        "counts": {key: len(items) for key, items in groups.items()},
        **{key: items[:limit] for key, items in groups.items()},
    }
