import json
from pathlib import Path

import pytest

from routes.console import main


def test_keyword_evidence_search_isolated_and_versioned(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("TODA_DATABASE_URL", f"sqlite:///{tmp_path / 'toda.sqlite3'}")
    monkeypatch.setenv("TODA_SOURCES_FILE", str(tmp_path / "sources.json"))
    main(["migrate"])
    main(
        [
            "sources",
            "add",
            "procurement",
            "--name",
            "wb",
            "--location",
            "https://example.org/procurement",
        ]
    )
    source_data = json.loads(Path("tests/fixtures/procurement_sample.json").read_text())
    fixture = tmp_path / "data.json"
    fixture.write_text(json.dumps(source_data))
    main(["sources", "collect", "wb", "--fixture", str(fixture)])
    capsys.readouterr()
    args = ["knowledge", "search", "website workflow", "--source", "wb", "--fixture"]
    main(args)
    record = json.loads(capsys.readouterr().out)["results"][0]
    assert record["external_id"] == "sample-cms"
    assert record["version"] == 1
    assert record["trust"] == "unverified_source_content"
    assert record["url"] == "https://example.org/notices/sample-cms"
    assert record["matched_terms"] == ["website", "workflow"]
    assert len(record["content_hash"]) == 64
    main(["knowledge", "search", "website", "--source", "wb"])
    assert json.loads(capsys.readouterr().out)["results"] == []
    source_data["data"][0]["bid_description"] = "Synthetic website platform"
    fixture.write_text(json.dumps(source_data))
    main(["sources", "collect", "wb", "--fixture", str(fixture)])
    capsys.readouterr()
    main(args)
    assert json.loads(capsys.readouterr().out)["results"][0]["version"] == 2
    main([*args, "--history"])
    records = json.loads(capsys.readouterr().out)["results"]
    assert {r["version"] for r in records} == {1, 2}
    assert next(r for r in records if r["version"] == 1)["stale"]
    main(["sources", "disable", "wb"])
    with pytest.raises(SystemExit):
        main(args)
