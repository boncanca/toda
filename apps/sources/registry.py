"""Local, opt-in source configuration. Never performs network requests."""

import json
import os
import tempfile
from pathlib import Path
from typing import Literal
from urllib.parse import parse_qsl, urlsplit

from pydantic import BaseModel, ConfigDict, Field, model_validator

SourceKind = Literal["kalshi", "procurement", "rss", "github", "http", "documents"]
CATALOG: dict[str, tuple[str, str, str | None]] = {
    "kalshi": ("Kalshi public market research", "", "http"),
    "procurement": ("Procurement portal (public JSON API)", "HTTPS endpoint", "http"),
    "rss": ("RSS or Atom news feed", "HTTPS feed URL", "rss"),
    "github": ("GitHub repository issues", "owner/repository", "http"),
    "http": ("Custom public JSON API", "HTTPS endpoint", "http"),
    "documents": ("Local document inventory", "Directory path", None),
}


class Source(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    name: str = Field(pattern=r"^[a-z][a-z0-9_-]{0,63}$")
    kind: SourceKind
    location: str = Field(default="", max_length=2048)
    enabled: bool = True
    interval_minutes: int = Field(default=60, ge=5, le=10080)
    token_env: str | None = Field(default=None, pattern=r"^[A-Z_][A-Z0-9_]{0,127}$")

    @model_validator(mode="after")
    def validate_location(self) -> "Source":
        if self.kind == "kalshi":
            if self.location or self.token_env:
                raise ValueError("Kalshi uses a fixed public market-data endpoint, without keys")
        elif self.kind == "github":
            parts = self.location.split("/")
            if len(parts) != 2 or any(
                not part
                or part in {".", ".."}
                or not all(c.isascii() and (c.isalnum() or c in "._-") for c in part)
                for part in parts
            ):
                raise ValueError("GitHub location must be owner/repository")
        elif self.kind == "documents":
            if not self.location.strip():
                raise ValueError("A local directory is required")
        else:
            url = urlsplit(self.location)
            if (
                url.scheme != "https"
                or not url.hostname
                or url.username
                or url.password
                or url.fragment
            ):
                raise ValueError("Use an HTTPS URL without embedded credentials or fragments")
            forbidden = {
                "token",
                "api_key",
                "apikey",
                "key",
                "password",
                "signature",
                "access_token",
            }
            if any(key.lower() in forbidden for key, _ in parse_qsl(url.query)):
                raise ValueError("Do not put credentials in URLs; use an environment variable")
        if self.token_env and self.kind not in {"github", "http", "procurement"}:
            raise ValueError("This source does not accept credentials")
        return self


class SourceRegistry:
    def __init__(self, path: Path) -> None:
        self.path = path

    def load(self) -> dict[str, Source]:
        if not self.path.exists():
            return {}
        entries = json.loads(self.path.read_text(encoding="utf-8"))
        if not isinstance(entries, list):
            raise ValueError("Source configuration must be a list")
        sources: dict[str, Source] = {}
        for entry in entries:
            source = Source.model_validate(entry)
            if source.name in sources:
                raise ValueError("Duplicate source names in configuration")
            sources[source.name] = source
        return sources

    def save(self, sources: dict[str, Source]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        # A same-directory temporary file avoids partial writes and has private permissions.
        path = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w", encoding="utf-8", dir=self.path.parent, delete=False
            ) as temporary:
                path = Path(temporary.name)
                json.dump([s.model_dump() for s in sources.values()], temporary, indent=2)
                temporary.write("\n")
            os.replace(path, self.path)
        finally:
            if path is not None:
                path.unlink(missing_ok=True)
