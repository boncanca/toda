import json
from pathlib import Path

import pytest

from routes.console import main


@pytest.fixture
def evaluation_env(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("TODA_DATABASE_URL", f"sqlite:///{tmp_path / 'toda.sqlite3'}")
    monkeypatch.setenv("TODA_SOURCES_FILE", str(tmp_path / "sources.json"))
    main(["migrate"])
    main(
        [
            "sources",
            "add",
            "procurement",
            "--name",
            "world-bank-ghana",
            "--location",
            "https://example.org/procurement",
        ]
    )
    fixture = tmp_path / "data.json"
    fixture.write_text(Path("tests/fixtures/procurement_sample.json").read_text())
    goal = tmp_path / "goal.json"
    goal.write_text(Path("tests/fixtures/procurement_goal.json").read_text())
    main(["sources", "collect", "world-bank-ghana", "--fixture", str(fixture)])
    capsys.readouterr()
    return goal, fixture


def test_report_separates_watch_review_and_excluded(evaluation_env, capsys):
    goal, _ = evaluation_env
    main(["evaluate", "--goal", str(goal), "--fixture"])
    result = json.loads(capsys.readouterr().out)
    assert result["mode"] == "fixture"
    assert result["counts"] == {"qualified": 0, "review": 1, "watch": 1, "excluded": 1}
    assert result["review"][0]["external_id"] == "sample-cms"
    assert result["review"][0]["score"] == 75
    assert result["review"][0]["url"].startswith("https://example.org/")
    assert "Eligibility needs human verification" in result["review"][0]["reasons"]
    main(["report", str(result["run_id"])])
    assert json.loads(capsys.readouterr().out) == result


def test_eligibility_requires_version_specific_review(evaluation_env, capsys):
    goal, fixture = evaluation_env
    main(["evaluate", "--goal", str(goal), "--fixture"])
    report = json.loads(capsys.readouterr().out)
    sample = report["review"][0]
    config = json.loads(goal.read_text())
    config["eligibility_reviews"] = [
        {
            "source": "world-bank-ghana",
            "external_id": sample["external_id"],
            "content_hash": sample["content_hash"],
            "result": "eligible",
            "evidence": "Synthetic reviewer confirmation only",
        }
    ]
    goal.write_text(json.dumps(config))
    main(["evaluate", "--goal", str(goal), "--fixture"])
    assert json.loads(capsys.readouterr().out)["counts"]["qualified"] == 1
    batch = json.loads(fixture.read_text())
    batch["data"][0]["deadline_date"] = "2099-02-15"
    fixture.write_text(json.dumps(batch))
    main(["sources", "collect", "world-bank-ghana", "--fixture", str(fixture)])
    capsys.readouterr()
    main(["evaluate", "--goal", str(goal), "--fixture"])
    assert json.loads(capsys.readouterr().out)["counts"]["qualified"] == 0


def test_fixture_not_reported_as_live(evaluation_env, capsys):
    goal, _ = evaluation_env
    main(["evaluate", "--goal", str(goal)])
    result = json.loads(capsys.readouterr().out)
    assert result["mode"] == "live"
    assert sum(result["counts"].values()) == 0
    assert result["source_statuses"][0]["status"] == "never_collected"


def test_invalid_weights_rejected(evaluation_env):
    goal, _ = evaluation_env
    data = json.loads(goal.read_text())
    data["weights"] = {"relevance": 100}
    goal.write_text(json.dumps(data))
    with pytest.raises(SystemExit):
        main(["evaluate", "--goal", str(goal), "--fixture"])
