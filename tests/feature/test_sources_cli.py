import json
import os
from pathlib import Path

import pytest

from routes.console import main


@pytest.fixture
def config_file(tmp_path, monkeypatch):
    path = tmp_path / "sources.json"
    monkeypatch.setenv("TODA_SOURCES_FILE", str(path))
    return path


def test_interactive_setup_and_management(config_file, monkeypatch, capsys):
    answers = iter(["1,4,6", "boncanca/toda", str(config_file.parent / "documents")])
    monkeypatch.setattr("builtins.input", lambda _: next(answers))
    main(["setup"])
    entries = json.loads(config_file.read_text())
    assert [entry["kind"] for entry in entries] == ["kalshi", "github", "documents"]
    assert config_file.stat().st_mode & 0o777 == 0o600
    assert "uv sync --locked --extra http" in capsys.readouterr().out

    main(
        [
            "sources",
            "configure",
            "github",
            "--interval-minutes",
            "120",
            "--token-env",
            "MY_GITHUB_TOKEN",
        ]
    )
    main(["sources", "disable", "github"])
    main(["sources", "remove", "documents"])
    capsys.readouterr()
    main(["sources", "list"])
    rows = json.loads(capsys.readouterr().out)
    assert rows[1]["enabled"] is False
    assert rows[1]["interval_minutes"] == 120
    assert rows[1]["token_env"] == "MY_GITHUB_TOKEN"  # noqa: S105 - variable name only
    assert len(rows) == 2
    main(["sources", "enable", "github"])
    main(["sources", "configure", "github", "--clear-token"])
    assert json.loads(config_file.read_text())[1]["token_env"] is None


def test_setup_preserves_existing_source(config_file, monkeypatch):
    main(["sources", "add", "github", "--location", "owner/repo", "--interval-minutes", "20"])
    monkeypatch.setattr("builtins.input", lambda _: "4")
    main(["setup"])
    assert json.loads(config_file.read_text())[0]["interval_minutes"] == 20


def test_invalid_configuration_does_not_overwrite(config_file, capsys):
    main(["sources", "add", "kalshi"])
    previous = config_file.read_bytes()
    with pytest.raises(SystemExit):
        main(["sources", "add", "http", "--location", "https://user:secret@example.com/api"])
    assert "secret" not in capsys.readouterr().err
    assert config_file.read_bytes() == previous
    with pytest.raises(SystemExit):
        main(["sources", "add", "kalshi", "--token-env", "CALSHI_API_KEY"])
    assert config_file.read_bytes() == previous
    with pytest.raises(SystemExit):
        main(["sources", "configure", "kalshi", "--interval-minutes", "0"])
    assert config_file.read_bytes() == previous


def test_document_preview_and_disable(config_file, tmp_path, capsys):
    directory = tmp_path / "docs"
    directory.mkdir()
    (directory / "note.md").write_text("sample")
    (directory / "secret.env").write_text("private")
    os.symlink(Path(directory / "note.md"), directory / "linked.md")
    main(["sources", "add", "documents", "--location", str(directory)])
    capsys.readouterr()
    main(["sources", "preview", "documents"])
    assert json.loads(capsys.readouterr().out) == [{"name": "note.md", "bytes": 6}]
    main(["sources", "disable", "documents"])
    with pytest.raises(SystemExit):
        main(["sources", "preview", "documents"])


def test_corrupt_config_never_overwritten(config_file):
    config_file.write_text("not-json")
    with pytest.raises(SystemExit):
        main(["sources", "add", "kalshi"])
    assert config_file.read_text() == "not-json"
