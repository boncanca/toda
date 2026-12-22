import json

import pytest

from routes.console import main


def test_proposal_insufficient_data_is_idempotent_and_not_exported(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("TODA_DATABASE_URL", f"sqlite:///{tmp_path / 'toda.sqlite3'}")
    monkeypatch.setenv("TODA_SOURCES_FILE", str(tmp_path / "sources.json"))
    main(["migrate"])
    args = ["learning", "propose", "--goal", "tests/fixtures/procurement_goal.json", "--fixture"]
    capsys.readouterr()
    main(args)
    first = json.loads(capsys.readouterr().out)
    assert first["status"] == "insufficient_data"
    main(args)
    assert json.loads(capsys.readouterr().out) == first
    output = tmp_path / "proposal.json"
    with pytest.raises(SystemExit):
        main(
            [
                "learning",
                "export",
                str(first["id"]),
                "--goal",
                "tests/fixtures/procurement_goal.json",
                "--output",
                str(output),
                "--reviewed",
            ]
        )
    assert not output.exists()


def test_real_feedback_flows_to_proposal_in_fixture_scope(tmp_path, monkeypatch, capsys):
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
    main(
        [
            "sources",
            "collect",
            "world-bank-ghana",
            "--fixture",
            "tests/fixtures/procurement_sample.json",
        ]
    )
    capsys.readouterr()
    main(["evaluate", "--goal", "tests/fixtures/procurement_goal.json", "--fixture"])
    run = json.loads(capsys.readouterr().out)
    main(["feedback", "record", str(run["review"][0]["decision_id"]), "--judgment", "accepted"])
    capsys.readouterr()
    main(["learning", "propose", "--goal", "tests/fixtures/procurement_goal.json", "--fixture"])
    result = json.loads(capsys.readouterr().out)
    assert result["status"] == "insufficient_data"
    assert result["metrics"]["total"] == 1
    main(["learning", "propose", "--goal", "tests/fixtures/procurement_goal.json"])
    assert json.loads(capsys.readouterr().out)["metrics"]["total"] == 0
