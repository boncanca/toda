from apps.learning.tuning import Example, tune

WEIGHTS = {"relevance": 40, "eligibility": 25, "timeliness": 15, "feasibility": 10, "evidence": 10}


def make_example(index, positive):
    features = {
        "relevance": 1.0,
        "eligibility": 0.0,
        "timeliness": 0.0,
        "feasibility": float(positive),
        "evidence": float(not positive),
    }
    return Example(
        identity=str(index),
        decision_id=index,
        feedback_id=index,
        evaluated_at=index * 100,
        reviewed_at=index * 100 + 1,
        qualified=False,
        label=positive,
        features=features,
    )


def test_weight_tuning_can_propose_but_requires_review():
    data = [make_example(i, i % 2 == 0) for i in range(1, 37)]
    result = tune(data, WEIGHTS)
    assert result["status"] == "review_required"
    assert result["metrics"]["candidate_holdout_auc"] > result["metrics"]["baseline_holdout_auc"]
    assert sum(result["candidate"].values()) == 100
    assert WEIGHTS["evidence"] == 10
    assert not set(result["metrics"]["train_decisions"]) & set(
        result["metrics"]["holdout_decisions"]
    )


def test_tuning_abstains_with_small_or_future_label_data():
    assert tune([make_example(1, True)], WEIGHTS)["status"] == "insufficient_data"
    data = [make_example(i, i % 2 == 0) for i in range(1, 37)]
    late = [
        Example(
            x.identity,
            x.decision_id,
            x.feedback_id,
            x.evaluated_at,
            100000,
            x.qualified,
            x.label,
            x.features,
        )
        for x in data
    ]
    assert tune(late, WEIGHTS)["status"] == "insufficient_data"
    assert tune(data + data, WEIGHTS)["metrics"]["total"] == 36
