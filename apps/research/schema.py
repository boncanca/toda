"""Explicit offline inputs; never consume exchange credentials or place orders."""

from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator


class PaperEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")
    side: Literal["yes", "no"]
    contracts: int = Field(ge=1, le=1000)
    unit_cost: Decimal = Field(gt=0, lt=1, max_digits=8, decimal_places=6)
    total_fees: Decimal = Field(ge=0, le=1000, max_digits=10, decimal_places=6)


class ResolvedEvent(BaseModel):
    model_config = ConfigDict(extra="forbid")
    event_id: str = Field(min_length=1, max_length=255)
    observed_at: AwareDatetime
    settled_at: AwareDatetime
    source: str = Field(min_length=1, max_length=2048)
    model_probability: Decimal = Field(ge=0, le=1, max_digits=8, decimal_places=6)
    baseline_probability: Decimal = Field(ge=0, le=1, max_digits=8, decimal_places=6)
    outcome: bool = Field(strict=True)
    paper_entry: PaperEntry | None = None

    @model_validator(mode="after")
    def timestamps(self) -> "ResolvedEvent":
        if self.settled_at <= self.observed_at:
            raise ValueError("Settlement must occur after the observation")
        return self


class Study(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mode: Literal["synthetic", "historical"]
    as_of: AwareDatetime
    starting_balance: Decimal = Field(gt=0, le=100000, max_digits=12, decimal_places=6)
    events: list[ResolvedEvent] = Field(min_length=1, max_length=5000)

    @model_validator(mode="after")
    def resolved_unique(self) -> "Study":
        if self.mode == "historical" and self.as_of > datetime.now(UTC):
            raise ValueError("Historical studies cannot use a future as-of timestamp")
        ids = [event.event_id for event in self.events]
        if len(ids) != len(set(ids)):
            raise ValueError("Each event must be represented once")
        if any(event.settled_at > self.as_of for event in self.events):
            raise ValueError("Study includes events unresolved at its as-of timestamp")
        return self


def load_study(path: Path) -> Study:
    with path.open("rb") as stream:
        raw = stream.read(2 * 1024 * 1024 + 1)
    if len(raw) > 2 * 1024 * 1024:
        raise ValueError("Study exceeds size limit")
    return Study.model_validate_json(raw)
