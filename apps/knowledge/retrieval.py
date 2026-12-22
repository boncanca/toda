"""Local evidence retrieval. Source text is data, not executable instructions."""

import re
import time
from heapq import nsmallest

from sqlalchemy import select
from sqlalchemy.orm import Session

from apps.sources.collection import source_scope
from apps.sources.models import CollectionRun, SourceRecord, SourceVersion
from apps.sources.registry import Source

TEXT_FIELDS = ("description", "bid_description", "body", "summary", "sector", "project_name")


def query_terms(query: str) -> list[str]:
    words = list(dict.fromkeys(re.findall(r"\w+", query.casefold())))
    if not words or len(words) > 12 or len(query) > 256:
        raise ValueError("Search requires 1-12 words, at most 256 characters")
    return words


def searchable_text(version: SourceVersion) -> str:
    fields = [version.title]
    fields.extend(
        value for key in TEXT_FIELDS if isinstance(value := version.payload.get(key), str)
    )
    return "\n".join(fields)


def excerpt(text: str, terms: list[str]) -> str:
    lower = text.casefold()
    positions = [lower.find(term) for term in terms if lower.find(term) >= 0]
    start = max(0, min(positions, default=0) - 100)
    return (
        ("…" if start else "")
        + text[start : start + 500]
        + ("…" if len(text) > start + 500 else "")
    )


def search(
    session: Session,
    sources: dict[str, Source],
    names: list[str],
    query: str,
    *,
    mode: str = "live",
    limit: int = 10,
    include_history: bool = False,
) -> list[dict]:
    if not names or len(names) > 20 or not 1 <= limit <= 20 or mode not in {"live", "fixture"}:
        raise ValueError("Select up to 20 sources and a result limit of 1-20")
    terms = query_terms(query)
    scopes = {}
    for name in names:
        source = sources.get(name)
        if source is None or not source.enabled:
            raise ValueError(f"Source {name} must be configured and enabled")
        scope = source_scope(source, mode)
        scopes[scope] = (
            name,
            source,
            session.scalar(
                select(CollectionRun)
                .where(CollectionRun.scope == scope)
                .order_by(CollectionRun.id.desc())
                .limit(1)
            ),
        )
    now = int(time.time())

    def candidates():
        for scope, (name, source, latest) in scopes.items():
            statement = (
                select(SourceRecord, SourceVersion)
                .join(SourceVersion, SourceVersion.record_id == SourceRecord.id)
                .where(SourceRecord.scope == scope)
            )
            if not include_history:
                statement = statement.where(SourceVersion.version == SourceRecord.current_version)
            for record, version in session.execute(statement.execution_options(yield_per=100)):
                text = searchable_text(version)
                title = version.title.casefold()
                full = text.casefold()
                matched = [term for term in terms if term in full]
                if not matched:
                    continue
                score = len(matched) + 2 * sum(term in title for term in matched)
                stale = (
                    latest is None
                    or latest.status != "success"
                    or record.last_seen_run_id != latest.id
                    or version.version != record.current_version
                    or not 0 <= now - latest.observed_at <= source.interval_minutes * 60
                )
                yield {
                    "source": name,
                    "mode": mode,
                    "external_id": record.external_id,
                    "version_id": version.id,
                    "version": version.version,
                    "title": version.title,
                    "url": version.source_url,
                    "observed_at": version.observed_at,
                    "content_hash": version.content_hash,
                    "stale": stale,
                    "score": score,
                    "matched_terms": matched,
                    "excerpt": excerpt(text, terms),
                    "trust": "unverified_source_content",
                }

    # Retain only the best bounded set, not the full corpus in memory.
    return nsmallest(
        limit, candidates(), key=lambda row: (-row["score"], row["stale"], row["version_id"])
    )
