"""Deterministic procurement baseline. Source assertions never grant eligibility."""

import re
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

from apps.goals.schema import Goal
from apps.sources.models import SourceRecord, SourceVersion

EVALUATOR_VERSION = "procurement-rules-v1"


@dataclass
class Decision:
    disposition: str
    reasons: list[str] = field(default_factory=list)
    breakdown: dict[str, int] = field(default_factory=dict)

    @property
    def score(self) -> int:
        return sum(self.breakdown.values())


def text_value(payload: dict, *keys: str) -> str:
    return next(
        (
            payload[key].strip()
            for key in keys
            if isinstance(payload.get(key), str) and payload[key].strip()
        ),
        "",
    )


def matches(text: str, terms: list[str]) -> list[str]:
    return [
        term
        for term in terms
        if re.search(r"(?<!\w)" + re.escape(term.casefold()) + r"(?!\w)", text.casefold())
    ]


def deadline_state(raw: str, now: datetime, timezone: str) -> str:
    if not raw:
        return "missing"
    local_today = now.astimezone(ZoneInfo(timezone)).date()
    day = None
    try:
        day = date.fromisoformat(raw)
    except ValueError:
        try:
            day = datetime.strptime(raw, "%d-%b-%Y").date()
        except ValueError:
            pass
    if day is not None:
        if day < local_today:
            return "expired"
        return "today_unknown_time" if day == local_today else "date_only"
    try:
        timestamp = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        if timestamp.tzinfo is None:
            return "unknown"
        return "expired" if timestamp.astimezone(UTC) <= now else "future"
    except ValueError:
        return "unknown"


def evaluate_record(
    goal: Goal,
    record: SourceRecord,
    version: SourceVersion,
    *,
    now: datetime,
    stale: bool,
    source_name: str,
) -> Decision:
    payload = version.payload
    status = text_value(payload, "status").casefold()
    notice = text_value(payload, "notice_type", "type").casefold()
    deadline = deadline_state(text_value(payload, "deadline", "deadline_date"), now, goal.timezone)
    text = " ".join(
        [
            version.title,
            text_value(payload, "description", "bid_description"),
            text_value(payload, "sector", "procurement_category"),
        ]
    )
    relevant = matches(text, goal.relevant_terms)
    excluded = matches(text, goal.excluded_terms)
    country = text_value(payload, "country_name", "country")
    country_match = not goal.countries or country.casefold() in {
        c.casefold() for c in goal.countries
    }

    if status in {"cancelled", "canceled", "closed", "draft", "expired", "awarded"} or (
        "award" in notice or "cancellation" in notice
    ):
        return Decision("excluded", ["Notice is not active"])
    if deadline == "expired":
        return Decision("excluded", ["Deadline has passed"])
    if goal.countries and country and not country_match:
        return Decision("excluded", ["Country outside goal scope"])
    if excluded or not relevant:
        return Decision("excluded", ["Service mismatch"])

    review = next(
        (
            review
            for review in goal.eligibility_reviews
            if review.source == source_name
            and review.external_id == record.external_id
            and review.content_hash == version.content_hash
        ),
        None,
    )
    if review is not None and review.result == "ineligible":
        return Decision("excluded", ["Reviewer confirmed ineligibility"])
    eligible = review is not None and review.result == "eligible"
    evidence = bool(version.source_url and version.title)
    feasibility = matches(text, goal.feasibility_terms)
    weights = goal.weights
    breakdown = {
        "relevance": weights.relevance,
        "eligibility": weights.eligibility if eligible else 0,
        "timeliness": weights.timeliness if deadline in {"future", "date_only"} else 0,
        "feasibility": weights.feasibility if feasibility else 0,
        "evidence": weights.evidence if evidence else 0,
    }
    reasons = ["Matched: " + ", ".join(relevant)]
    if feasibility:
        reasons.append("Feasibility keywords: " + ", ".join(feasibility))
    if eligible:
        reasons.append("Eligibility reviewed: " + review.evidence)
    else:
        reasons.append("Eligibility needs human verification")
    if deadline == "date_only":
        reasons.append("Deadline date known; exact closing time unverified")
    elif deadline != "future":
        reasons.append("Deadline needs verification: " + deadline)
    if stale:
        reasons.append("Source observation is stale; re-check before acting")
    if not country_match:
        reasons.append("Country needs verification")
    if not evidence:
        reasons.append("Source link missing")
    if "general procurement notice" in notice:
        return Decision(
            "watch", reasons + ["General notice; monitor for specific tenders"], breakdown
        )
    actionable_notice = any(
        term in notice
        for term in (
            "request for expression",
            "request for bids",
            "request for proposals",
            "request for quotation",
            "invitation for bids",
            "specific procurement notice",
        )
    )
    if not actionable_notice:
        reasons.append("Actionable notice type needs verification")
    qualified = (
        eligible
        and not stale
        and country_match
        and evidence
        and deadline in {"future", "date_only"}
        and actionable_notice
    )
    return Decision("qualified" if qualified else "review", reasons, breakdown)
