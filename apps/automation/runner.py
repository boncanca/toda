"""One opt-in local scheduler tick; cron or a process supervisor owns the cadence."""

import time
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from apps.evaluation.models import EvaluationRun
from apps.evaluation.procurement import deadline_state, text_value
from apps.evaluation.service import report, run_evaluation
from apps.goals.schema import Goal
from apps.learning.service import propose, summary
from apps.sources.collection import collect, digest, run_summary, source_scope
from apps.sources.models import CollectionRun, SourceRecord, SourceVersion
from apps.sources.registry import Source
from config.settings import Settings


@contextmanager
def single_worker(path: Path):
    # A local OS advisory lock releases on process exit, including a crash.
    try:
        import fcntl
    except ImportError:
        raise ValueError("The local scheduler requires a POSIX system") from None
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as lock:
        try:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            yield False
            return
        try:
            yield True
        finally:
            fcntl.flock(lock.fileno(), fcntl.LOCK_UN)


def paused(settings: Settings) -> bool:
    return not settings.automation_enabled or settings.automation_pause_file.exists()


def due(session: Session, source: Source, mode: str, now: int) -> tuple[bool, int]:
    recent = list(
        session.scalars(
            select(CollectionRun)
            .where(CollectionRun.scope == source_scope(source, mode))
            .order_by(CollectionRun.id.desc())
            .limit(8)
        )
    )
    if not recent:
        return True, 0
    last = recent[0]
    if last.status == "success":
        wait = source.interval_minutes * 60
    else:
        failures = 0
        for run in recent:
            if run.status != "failed":
                break
            failures += 1
        # Back off after failures, capped at an hour; no immediate request loops.
        wait = min(3600, 300 * 2 ** max(0, failures - 1))
    return now >= last.observed_at + wait, last.observed_at


def tick(
    factory: sessionmaker,
    goal: Goal,
    sources: dict[str, Source],
    settings: Settings,
    *,
    fixture_dir: Path | None = None,
    limit: int = 10,
) -> dict:
    if paused(settings):
        return {"status": "paused", "collections": []}
    if not 1 <= limit <= 50:
        raise ValueError("Collection limit must be between 1 and 50")
    mode = "fixture" if fixture_dir is not None else "live"
    selected = {}
    for name in goal.sources:
        source = sources.get(name)
        if source is None or not source.enabled or source.kind != "procurement":
            raise ValueError(f"Goal source {name} must be an enabled procurement source")
        scope = source_scope(source, mode)
        if scope in selected:
            raise ValueError("Goal contains duplicate source endpoints")
        selected[scope] = source

    with single_worker(settings.automation_lock_file) as acquired:
        if not acquired:
            return {"status": "busy", "collections": []}
        now = int(time.time())
        scheduled = []
        with factory() as session:
            for source in selected.values():
                is_due, last_attempt = due(session, source, mode, now)
                if is_due:
                    scheduled.append((last_attempt, source))
        summaries = []
        for _, source in sorted(scheduled, key=lambda item: (item[0], item[1].name))[
            : settings.automation_max_sources
        ]:
            if paused(settings):
                return {"status": "paused", "collections": summaries}
            fixture = fixture_dir / f"{source.name}.json" if fixture_dir is not None else None
            summaries.append(run_summary(collect(factory, source, limit=limit, fixture=fixture)))
        if paused(settings):
            return {"status": "paused", "collections": summaries}

        now = int(time.time())
        with factory() as session:
            previous = session.scalar(
                select(EvaluationRun)
                .where(
                    EvaluationRun.goal_hash == digest(goal.model_dump(mode="json")),
                    EvaluationRun.mode == mode,
                )
                .order_by(EvaluationRun.id.desc())
                .limit(1)
            )
            current = {}
            overdue = {}
            for scope, source in selected.items():
                latest = session.scalar(
                    select(CollectionRun)
                    .where(CollectionRun.scope == scope)
                    .order_by(CollectionRun.id.desc())
                    .limit(1)
                )
                current[scope] = latest.id if latest else None
                overdue[scope] = (
                    latest is None
                    or not 0 <= now - latest.observed_at <= source.interval_minutes * 60
                )
            old = (
                {
                    row.get("scope"): row.get("collection_run_id")
                    for row in previous.goal_snapshot.get("source_statuses", [])
                }
                if previous
                else {}
            )
            old_overdue = (
                {
                    row.get("scope"): row.get("overdue")
                    for row in previous.goal_snapshot.get("source_statuses", [])
                }
                if previous
                else {}
            )
            time_changed = False
            if previous and current == old:
                rows = session.scalars(
                    select(SourceVersion)
                    .join(
                        SourceRecord,
                        (SourceVersion.record_id == SourceRecord.id)
                        & (SourceVersion.version == SourceRecord.current_version),
                    )
                    .where(SourceRecord.scope.in_(selected))
                )
                before = datetime.fromtimestamp(previous.evaluated_at, UTC)
                after = datetime.fromtimestamp(now, UTC)
                for version in rows:
                    raw = text_value(version.payload, "deadline", "deadline_date")
                    if deadline_state(raw, before, goal.timezone) != deadline_state(
                        raw, after, goal.timezone
                    ):
                        time_changed = True
                        break
        learning = None
        if settings.automation_learning_enabled and not paused(settings):
            with factory.begin() as session:
                learning = summary(propose(session, goal, mode))
        if (
            not summaries
            and previous is not None
            and current == old
            and overdue == old_overdue
            and not time_changed
        ):
            return {
                "status": "idle",
                "collections": [],
                "run_id": previous.id,
                "learning": learning,
            }
        result = run_evaluation(
            factory, goal, sources, mode=mode, now=datetime.fromtimestamp(now, UTC)
        )
        with factory() as session:
            evaluation = report(session, result["run_id"])
        return {
            "status": "completed",
            "mode": mode,
            "collections": summaries,
            "evaluation": evaluation,
            "learning": learning,
        }
