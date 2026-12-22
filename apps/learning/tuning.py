"""Conservative offline ranking-weight proposals; hard gates never change."""

from dataclasses import asdict, dataclass
from itertools import groupby

ALGORITHM = "weight-neighbor-v1"
MIN_TRAIN = 20
MIN_HOLDOUT = 10
MIN_CLASS = 5


@dataclass(frozen=True)
class Example:
    identity: str
    decision_id: int
    feedback_id: int
    evaluated_at: int
    reviewed_at: int
    qualified: bool
    label: bool
    features: dict[str, float]


def ranking_key(example: Example, weights: dict[str, int]) -> tuple[bool, float]:
    return example.qualified, sum(weights[key] * example.features[key] for key in weights)


def auc(examples: list[Example], weights: dict[str, int]) -> float:
    """Reviewed-positive outranks reviewed-negative, with half-credit for ties."""
    positives = sum(example.label for example in examples)
    negatives = len(examples) - positives
    if not positives or not negatives:
        raise ValueError("Both classes required")
    concordance = 0.0
    negatives_below = 0
    ordered = sorted(examples, key=lambda x: ranking_key(x, weights))
    for _, group in groupby(ordered, key=lambda x: ranking_key(x, weights)):
        batch = list(group)
        p = sum(item.label for item in batch)
        n = len(batch) - p
        concordance += p * (negatives_below + n / 2)
        negatives_below += n
    return concordance / (positives * negatives)


def precision_top(examples: list[Example], weights: dict[str, int], k: int = 3) -> float:
    ordered = sorted(examples, key=lambda x: x.decision_id)
    ordered.sort(key=lambda x: ranking_key(x, weights), reverse=True)
    top = ordered[:k]
    return sum(item.label for item in top) / len(top)


def enough(examples: list[Example], minimum: int) -> bool:
    positive = sum(example.label for example in examples)
    return (
        len(examples) >= minimum and positive >= MIN_CLASS and len(examples) - positive >= MIN_CLASS
    )


def neighbors(weights: dict[str, int]):
    for donor, existing in weights.items():
        if existing < 5:
            continue
        for recipient, current in weights.items():
            # Zero-valued features have no observable contribution in the baseline.
            if recipient != donor and current > 0:
                proposal = dict(weights)
                proposal[donor] -= 5
                proposal[recipient] += 5
                yield proposal


def tune(examples: list[Example], baseline: dict[str, int]) -> dict:
    # Deduplicate identities before any split; a revision of the same tender must
    # never appear in both partitions. Use the first reviewed prediction.
    unique = {}
    for example in sorted(examples, key=lambda x: (x.evaluated_at, x.decision_id)):
        unique.setdefault(example.identity, example)
    ordered = list(unique.values())
    if not ordered:
        return {"status": "insufficient_data", "candidate": None, "metrics": {"total": 0}}
    cutoff = ordered[min(len(ordered) - 1, len(ordered) * 2 // 3)].evaluated_at
    training = [row for row in ordered if row.evaluated_at < cutoff and row.reviewed_at < cutoff]
    holdout = [row for row in ordered if row.evaluated_at >= cutoff]
    evidence = {
        "total": len(ordered),
        "train": len(training),
        "holdout": len(holdout),
        "cutoff": cutoff,
        "train_decisions": [row.decision_id for row in training],
        "holdout_decisions": [row.decision_id for row in holdout],
    }
    if not enough(training, MIN_TRAIN) or not enough(holdout, MIN_HOLDOUT):
        return {"status": "insufficient_data", "candidate": None, "metrics": evidence}
    initial = auc(training, baseline)
    proposals = list(neighbors(baseline))
    if not proposals:
        return {"status": "no_improvement", "candidate": None, "metrics": evidence}
    winner = max(proposals, key=lambda weights: auc(training, weights))
    train_score = auc(training, winner)
    if train_score < initial + 0.02:
        evidence.update({"baseline_train_auc": initial, "candidate_train_auc": train_score})
        return {"status": "no_improvement", "candidate": None, "metrics": evidence}
    # The holdout is checked once, on the candidate selected using training only.
    base_test = auc(holdout, baseline)
    new_test = auc(holdout, winner)
    base_top = precision_top(holdout, baseline)
    new_top = precision_top(holdout, winner)
    evidence.update(
        {
            "baseline_train_auc": initial,
            "candidate_train_auc": train_score,
            "baseline_holdout_auc": base_test,
            "candidate_holdout_auc": new_test,
            "baseline_holdout_top3": base_top,
            "candidate_holdout_top3": new_top,
        }
    )
    passed = train_score >= initial + 0.02 and new_test >= base_test + 0.02 and new_top >= base_top
    return {
        "status": "review_required" if passed else "no_improvement",
        "candidate": winner,
        "metrics": evidence,
    }


def fingerprint_data(examples: list[Example]) -> list[dict]:
    return [asdict(x) for x in sorted(examples, key=lambda row: row.decision_id)]
