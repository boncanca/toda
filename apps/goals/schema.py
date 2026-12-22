"""User-defined, explicit evaluation goals."""

from pathlib import Path
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class EligibilityReview(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source: str
    external_id: str
    content_hash: str = Field(pattern=r"^[a-f0-9]{64}$")
    result: Literal["eligible", "ineligible"]
    evidence: str = Field(min_length=1, max_length=2000)


class Weights(BaseModel):
    model_config = ConfigDict(extra="forbid")
    relevance: int = Field(default=40, ge=0, le=100)
    eligibility: int = Field(default=25, ge=0, le=100)
    timeliness: int = Field(default=15, ge=0, le=100)
    feasibility: int = Field(default=10, ge=0, le=100)
    evidence: int = Field(default=10, ge=0, le=100)

    @model_validator(mode="after")
    def total(self) -> "Weights":
        if sum(self.model_dump().values()) != 100:
            raise ValueError("Evaluation weights must add up to 100")
        return self


class Goal(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(pattern=r"^[a-z][a-z0-9_-]{0,63}$")
    sources: list[str] = Field(min_length=1, max_length=20)
    relevant_terms: list[str] = Field(min_length=1, max_length=100)
    excluded_terms: list[str] = Field(default_factory=list, max_length=100)
    countries: list[str] = Field(default_factory=list, max_length=100)
    feasibility_terms: list[str] = Field(default_factory=list, max_length=100)
    timezone: str = "UTC"
    weights: Weights = Field(default_factory=Weights)
    eligibility_reviews: list[EligibilityReview] = Field(default_factory=list, max_length=500)

    @field_validator(
        "sources", "relevant_terms", "excluded_terms", "countries", "feasibility_terms"
    )
    @classmethod
    def nonempty_values(cls, values: list[str]) -> list[str]:
        normalized = [value.strip() for value in values]
        if any(not value or len(value) > 128 for value in normalized):
            raise ValueError("Goal values must contain 1-128 characters")
        if len(set(normalized)) != len(normalized):
            raise ValueError("Goal values must be unique")
        return normalized

    @field_validator("timezone")
    @classmethod
    def valid_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError):
            raise ValueError("Use a valid IANA timezone") from None
        return value

    @model_validator(mode="after")
    def unique_reviews(self) -> "Goal":
        keys = [(r.source, r.external_id, r.content_hash) for r in self.eligibility_reviews]
        if len(set(keys)) != len(keys):
            raise ValueError("Conflicting eligibility reviews")
        return self


def load_goal(path: Path) -> Goal:
    with path.open("rb") as stream:
        raw = stream.read(1024 * 1024 + 1)
    if len(raw) > 1024 * 1024:
        raise ValueError("Goal configuration exceeds size limit")
    return Goal.model_validate_json(raw)
