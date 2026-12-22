"""Bounded collection with stable identities and immutable source revisions."""

import hashlib
import json
import time
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from apps.sources.models import CollectionRun, SourceRecord, SourceVersion
from apps.sources.readers import MAX_BYTES, preview
from apps.sources.registry import Source


def canonical_json(value: object) -> str:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    )


def digest(value: object) -> str:
    return hashlib.sha256(canonical_json(value).encode()).hexdigest()


def source_scope(source: Source, mode: str) -> str:
    # Different endpoints and offline fixtures cannot accidentally overwrite live history.
    location = source.location
    if source.kind == "documents":
        location = str(Path(location).expanduser().resolve())
    return digest([source.kind, location, mode])


def public_url(value: object) -> str | None:
    if not isinstance(value, str) or len(value) > 2048:
        return None
    url = urlsplit(value)
    if url.scheme not in {"http", "https"} or not url.hostname or url.username or url.password:
        return None
    return url._replace(fragment="").geturl()


@dataclass(frozen=True)
class Observation:
    external_id: str
    title: str
    source_url: str | None
    payload: dict


def normalize(source: Source, data: object, limit: int) -> list[Observation]:
    if isinstance(data, dict):
        arrays = [
            data[key]
            for key in ("data", "results", "items", "markets")
            if isinstance(data.get(key), list)
        ]
        if len(arrays) != 1:
            raise ValueError("Expected an unambiguous record array")
        data = arrays[0]
    if not isinstance(data, list):
        raise ValueError("Expected a record array")
    observations: dict[str, Observation] = {}
    for row in data[:limit]:
        if not isinstance(row, dict):
            raise ValueError("Each record must be an object")
        # Stable source-specific identities precede generic IDs or URL fallbacks.
        candidates = {
            "kalshi": ("ticker",),
            "github": ("id", "number"),
            "documents": ("name",),
            "rss": ("id", "url", "link"),
            "procurement": ("notice_id", "id", "reference"),
            "http": ("id", "uuid", "external_id", "reference"),
        }[source.kind]
        url = next(
            (
                u
                for field in ("html_url", "url", "link", "source_url")
                if (u := public_url(row.get(field))) is not None
            ),
            None,
        )
        raw_id = next(
            (
                row[field]
                for field in candidates
                if field in row and type(row[field]) in (str, int) and str(row[field]).strip()
            ),
            None,
        )
        if raw_id is None:
            raw_id = url
        if raw_id is None:
            raise ValueError("Record has no stable identifier")
        external_id = str(raw_id)
        if len(external_id) > 255:
            external_id = "sha256:" + digest(external_id)
        title = next(
            (
                row[field]
                for field in ("title", "bid_description", "name", "ticker")
                if isinstance(row.get(field), str) and row[field].strip()
            ),
            external_id,
        )
        observation = Observation(external_id, title, url, row)
        previous = observations.get(external_id)
        if previous is not None and digest(previous.payload) != digest(row):
            raise ValueError("Conflicting versions of one identity in the same batch")
        observations[external_id] = observation
    return list(observations.values())


def fixture_data(path: Path) -> object:
    with path.open("rb") as stream:
        raw = stream.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("Fixture exceeds collection size limit")
    return json.loads(raw)


def _run(
    source: Source, mode: str, observed: int, status: str, error: str | None = None
) -> CollectionRun:
    return CollectionRun(
        scope=source_scope(source, mode),
        source_name=source.name,
        source_kind=source.kind,
        mode=mode,
        observed_at=observed,
        status=status,
        received=0,
        created=0,
        changed=0,
        unchanged=0,
        error=error,
    )


def collect(
    factory: sessionmaker, source: Source, *, limit: int = 10, fixture: Path | None = None
) -> CollectionRun:
    if not source.enabled:
        raise ValueError("Source is disabled")
    if not 1 <= limit <= 50:
        raise ValueError("Collection limit must be between 1 and 50")
    mode = "fixture" if fixture is not None else "live"
    observed = int(time.time())
    try:
        data = fixture_data(fixture) if fixture is not None else preview(source, limit)
        observations = normalize(source, data, limit)
        # Validate serialization before any database changes.
        for item in observations:
            digest(item.payload)
    except (OSError, ValueError):
        # Avoid leaking source payloads, URLs, local paths or credentials in audit errors.
        with factory.begin() as session:
            run = _run(source, mode, observed, "failed", "source_fetch_or_normalization_failed")
            session.add(run)
        return run

    with factory.begin() as session:
        run = _run(source, mode, observed, "success")
        run.received = len(observations)
        session.add(run)
        session.flush()
        for item in observations:
            _save_observation(session, run, item)
    return run


def _save_observation(session: Session, run: CollectionRun, item: Observation) -> None:
    record = session.scalar(
        select(SourceRecord)
        .where(SourceRecord.scope == run.scope, SourceRecord.external_id == item.external_id)
        .with_for_update()
    )
    content_hash = digest(item.payload)
    if record is None:
        record = SourceRecord(
            scope=run.scope,
            external_id=item.external_id,
            source_name=run.source_name,
            source_kind=run.source_kind,
            mode=run.mode,
            first_seen=run.observed_at,
            last_seen=run.observed_at,
            last_seen_run_id=run.id,
            current_version=1,
        )
        session.add(record)
        session.flush()
        run.created += 1
    else:
        current = session.scalar(
            select(SourceVersion).where(
                SourceVersion.record_id == record.id,
                SourceVersion.version == record.current_version,
            )
        )
        record.last_seen = max(record.last_seen, run.observed_at)
        record.last_seen_run_id = run.id
        if current is not None and current.content_hash == content_hash:
            run.unchanged += 1
            return
        record.current_version += 1
        run.changed += 1
    session.add(
        SourceVersion(
            record_id=record.id,
            run_id=run.id,
            version=record.current_version,
            observed_at=run.observed_at,
            content_hash=content_hash,
            title=item.title,
            source_url=item.source_url,
            payload=item.payload,
        )
    )


def list_records(session: Session, source: Source, mode: str) -> list[dict]:
    scope = source_scope(source, mode)
    latest_run = session.scalar(
        select(CollectionRun)
        .where(CollectionRun.scope == scope)
        .order_by(CollectionRun.id.desc())
        .limit(1)
    )
    rows = session.execute(
        select(SourceRecord, SourceVersion)
        .join(
            SourceVersion,
            (SourceVersion.record_id == SourceRecord.id)
            & (SourceVersion.version == SourceRecord.current_version),
        )
        .where(SourceRecord.scope == scope)
        .order_by(SourceRecord.id)
    ).all()
    return [
        {
            "external_id": record.external_id,
            "mode": record.mode,
            "version": version.version,
            "title": version.title,
            "source_url": version.source_url,
            "last_seen": record.last_seen,
            "collection_status": latest_run.status if latest_run else "unknown",
            "stale": latest_run is None
            or latest_run.status != "success"
            or record.last_seen_run_id != latest_run.id,
        }
        for record, version in rows
    ]


def run_summary(run: CollectionRun) -> dict:
    return {
        key: getattr(run, key)
        for key in (
            "id",
            "source_name",
            "source_kind",
            "mode",
            "status",
            "observed_at",
            "received",
            "created",
            "changed",
            "unchanged",
            "error",
        )
    }


def history(session: Session, source: Source, external_id: str, mode: str) -> list[dict]:
    rows = session.scalars(
        select(SourceVersion)
        .join(SourceRecord)
        .where(
            SourceRecord.scope == source_scope(source, mode),
            SourceRecord.external_id == external_id,
        )
        .order_by(SourceVersion.version)
    ).all()
    return [
        {
            "version": row.version,
            "run_id": row.run_id,
            "observed_at": row.observed_at,
            "title": row.title,
            "source_url": row.source_url,
            "content_hash": row.content_hash,
            "payload": row.payload,
        }
        for row in rows
    ]
