import json
from pathlib import Path

import pytest

from routes.console import main


def test_offline_replay_no_future_cash_or_duplicate_run(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("TODA_DATABASE_URL", f"sqlite:///{tmp_path / 'toda.sqlite3'}")
    main(["migrate"])
    args = ["research", "replay", "tests/fixtures/synthetic_finance_study.json"]
    capsys.readouterr()
    main(args)
    result = json.loads(capsys.readouterr().out)
    assert result["mode"] == "synthetic"
    assert result["forecasts"]["model_brier"] == pytest.approx(0.125)
    assert result["forecasts"]["baseline_brier"] == pytest.approx(0.25)
    paper = result["paper"]
    assert paper["accepted_entries"] == 1 and paper["skipped_entries"] == 1
    assert paper["fees"] == "0.20"
    assert paper["ending_balance"] == "14.80"
    assert paper["minimum_available_cash"] == "4.80"
    main(args)
    assert json.loads(capsys.readouterr().out) == result
    main(["research", "show", str(result["run_id"])])
    assert json.loads(capsys.readouterr().out) == result


def test_reject_future_outcomes_and_duplicates(tmp_path, monkeypatch):
    monkeypatch.setenv("TODA_DATABASE_URL", f"sqlite:///{tmp_path / 'toda.sqlite3'}")
    main(["migrate"])
    data = json.loads(Path("tests/fixtures/synthetic_finance_study.json").read_text())
    path = tmp_path / "invalid.json"
    data["as_of"] = "2026-01-01T00:00:00Z"
    path.write_text(json.dumps(data))
    with pytest.raises(SystemExit):
        main(["research", "replay", str(path)])
    data["as_of"] = "2026-01-05T00:00:00Z"
    data["events"].append(data["events"][0])
    path.write_text(json.dumps(data))
    with pytest.raises(SystemExit):
        main(["research", "replay", str(path)])
