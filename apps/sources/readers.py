"""Bounded, explicit read-only previews; nothing is traded, posted, or ingested."""

import json
import os
from pathlib import Path
from typing import Any

from apps.sources.registry import CATALOG, Source

MAX_BYTES = 2 * 1024 * 1024
KALSHI_MARKETS = "https://external-api.kalshi.com/trade-api/v2/markets"


def required_extra(source: Source) -> str | None:
    return CATALOG[source.kind][2]


def preview(source: Source, limit: int = 10) -> Any:
    if not source.enabled:
        raise ValueError("Source is disabled")
    if not 1 <= limit <= 50:
        raise ValueError("Preview limit must be between 1 and 50")
    if source.kind == "documents":
        directory = Path(source.location).expanduser()
        if not directory.is_dir():
            raise ValueError("Configured document directory does not exist")
        result = []
        for item in directory.iterdir():
            if item.is_symlink() or not item.is_file():
                continue
            if item.suffix.lower() in {".txt", ".md", ".pdf", ".docx", ".csv", ".json", ".html"}:
                result.append({"name": item.name, "bytes": item.stat().st_size})
            if len(result) >= limit:
                break
        return result

    try:
        import httpx
    except ImportError:
        raise ValueError("Install the selected source extra with uv sync --extra http") from None

    if source.kind == "rss":
        try:
            import feedparser
        except ImportError:
            raise ValueError("Install RSS support with uv sync --locked --extra rss") from None

    headers = {"Accept": "application/json", "User-Agent": "TODA/0.1"}
    params: dict[str, str | int] = {}
    url = source.location
    if source.kind == "kalshi":
        url = KALSHI_MARKETS
        params = {"status": "open", "limit": limit}
    elif source.kind == "github":
        url = f"https://api.github.com/repos/{source.location}/issues"
        params = {"state": "open", "per_page": limit}
    elif source.kind == "rss":
        headers["Accept"] = "application/rss+xml, application/atom+xml, application/xml, text/xml"
    if source.token_env:
        token = os.environ.get(source.token_env)
        if not token:
            raise ValueError(f"Set the configured environment variable {source.token_env}")
        headers["Authorization"] = f"Bearer {token}"

    raw = bytearray()
    try:
        with httpx.Client(timeout=15, follow_redirects=False, trust_env=False) as client:
            with client.stream("GET", url, headers=headers, params=params or None) as response:
                if response.status_code != 200:
                    raise ValueError(f"Source returned HTTP {response.status_code}")
                for chunk in response.iter_bytes():
                    if len(raw) + len(chunk) > MAX_BYTES:
                        raise ValueError("Source response exceeds the preview size limit")
                    raw.extend(chunk)
    except httpx.HTTPError:
        raise ValueError("Source request failed; check the endpoint and connectivity") from None

    if source.kind == "rss":
        feed = feedparser.parse(bytes(raw))
        if feed.bozo and not feed.entries:
            raise ValueError("Invalid RSS or Atom feed")
        return [
            {"title": item.get("title", ""), "url": item.get("link", "")}
            for item in feed.entries[:limit]
        ]

    try:
        data = json.loads(raw)
    except (ValueError, UnicodeError):
        raise ValueError("Source did not return valid JSON") from None
    if source.kind == "kalshi":
        if not isinstance(data, dict) or not isinstance(data.get("markets"), list):
            raise ValueError("Unexpected Kalshi response format")
        return data["markets"][:limit]
    if isinstance(data, list):
        return data[:limit]
    if isinstance(data, dict):
        # A public API can wrap records in arbitrary keys. Limit top-level record arrays.
        return {
            key: value[:limit] if isinstance(value, list) else value for key, value in data.items()
        }
    return data
