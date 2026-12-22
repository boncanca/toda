import json
from pathlib import Path

from routes.console import main


def test_scheduler_opt_in_backoff_and_pause(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("TODA_DATABASE_URL", f"sqlite:///{tmp_path / 'toda.sqlite3'}")
    monkeypatch.setenv("TODA_SOURCES_FILE", str(tmp_path / "sources.json"))
    pause = tmp_path / "pause"
    monkeypatch.setenv("TODA_AUTOMATION_PAUSE_FILE", str(pause))
    monkeypatch.setenv("TODA_AUTOMATION_LOCK_FILE", str(tmp_path / "lock"))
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
    fixture_dir = tmp_path / "fixtures"
    fixture_dir.mkdir()
    fixture = fixture_dir / "world-bank-ghana.json"
    fixture.write_text(Path("tests/fixtures/procurement_sample.json").read_text())
    args = [
        "automation",
        "tick",
        "--goal",
        "tests/fixtures/procurement_goal.json",
        "--fixture-dir",
        str(fixture_dir),
    ]
    capsys.readouterr()
    main(args)
    assert json.loads(capsys.readouterr().out)["status"] == "paused"
    monkeypatch.setenv("TODA_AUTOMATION_ENABLED", "true")
    main(args)
    first = json.loads(capsys.readouterr().out)
    assert first["status"] == "completed"
    assert first["collections"][0]["created"] == 3
    assert first["evaluation"]["mode"] == "fixture"
    main(args)
    assert json.loads(capsys.readouterr().out)["status"] == "idle"
    pause.touch()
    main(args)
    assert json.loads(capsys.readouterr().out)["status"] == "paused"


def test_failed_source_is_backed_off(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("TODA_DATABASE_URL", f"sqlite:///{tmp_path / 'toda.sqlite3'}")
    monkeypatch.setenv("TODA_SOURCES_FILE", str(tmp_path / "sources.json"))
    monkeypatch.setenv("TODA_AUTOMATION_PAUSE_FILE", str(tmp_path / "pause"))
    monkeypatch.setenv("TODA_AUTOMATION_LOCK_FILE", str(tmp_path / "lock"))
    monkeypatch.setenv("TODA_AUTOMATION_ENABLED", "true")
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
    capsys.readouterr()
    args = [
        "automation",
        "tick",
        "--goal",
        "tests/fixtures/procurement_goal.json",
        "--fixture-dir",
        str(tmp_path),
    ]
    main(args)
    report = json.loads(capsys.readouterr().out)
    assert report["collections"][0]["status"] == "failed"
    assert report["evaluation"]["source_statuses"][0]["status"] == "failed"
    main(args)
    assert json.loads(capsys.readouterr().out)["status"] == "idle"


def test_deadline_transition_re_evaluates_without_new_fetch(tmp_path, monkeypatch, capsys):
    import time
    from datetime import UTC, datetime

    monkeypatch.setenv("TODA_DATABASE_URL", f"sqlite:///{tmp_path / 'toda.sqlite3'}")
    monkeypatch.setenv("TODA_SOURCES_FILE", str(tmp_path / "sources.json"))
    monkeypatch.setenv("TODA_AUTOMATION_PAUSE_FILE", str(tmp_path / "pause"))
    monkeypatch.setenv("TODA_AUTOMATION_LOCK_FILE", str(tmp_path / "lock"))
    monkeypatch.setenv("TODA_AUTOMATION_ENABLED", "true")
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
    start = int(datetime(2026, 12, 22, 16, tzinfo=UTC).timestamp())
    monkeypatch.setattr(time, "time", lambda: start)
    data = {
        "data": [
            {
                "id": 1,
                "bid_description": "Website",
                "notice_type": "Request for Bids",
                "country_name": "Ghana",
                "deadline_date": "2026-12-22T16:01:00Z",
                "url": "https://example.org/notice",
            }
        ]
    }
    (tmp_path / "world-bank-ghana.json").write_text(json.dumps(data))
    capsys.readouterr()
    args = [
        "automation",
        "tick",
        "--goal",
        "tests/fixtures/procurement_goal.json",
        "--fixture-dir",
        str(tmp_path),
    ]
    main(args)
    assert json.loads(capsys.readouterr().out)["evaluation"]["counts"]["review"] == 1
    monkeypatch.setattr(time, "time", lambda: start + 61)
    main(args)
    result = json.loads(capsys.readouterr().out)
    assert result["collections"] == []
    assert result["evaluation"]["counts"]["excluded"] == 1
